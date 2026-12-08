"""
Convert Dify's Markdown answer into a LINE message list (presentation layer).

Rules:
- First extract Markdown images ![alt](url) into image messages; the remaining text is handled separately
- With FlexMessage enabled and text containing tables / links / code blocks, convert to flex; on failure fall back to plain text
- Plain text over 5000 characters is split at line breaks
- At most 5 messages in total
"""
import json
import logging
import re
from typing import List

from markdown_it import MarkdownIt

from .constants import LINE_MAX_TEXT, LINE_MAX_MESSAGES

logger = logging.getLogger(__name__)

# Markdown image syntax
_IMAGE_RE = re.compile(r"!\[[^\]]*\]\((https?://[^\s)]+)\)")
# Whether converting to FlexMessage is worthwhile: tables, links, code blocks
_RICH_RE = re.compile(r"\|.*\|.*\||\[.*\]\(.*\)|```", re.S)


def split_text(text: str, max_len: int = LINE_MAX_TEXT) -> List[str]:
    """Split long text into parts of at most max_len, splitting at line breaks where possible."""
    chunks: List[str] = []
    while len(text) > max_len:
        cut = text.rfind("\n", 0, max_len)
        if cut <= 0:
            cut = max_len
        chunks.append(text[:cut])
        text = text[cut:].lstrip("\n")
    if text or not chunks:
        chunks.append(text)
    return chunks


def text_message(text: str) -> dict:
    return {"type": "text", "text": text}


def image_message(url: str) -> dict:
    return {"type": "image", "originalContentUrl": url, "previewImageUrl": url}


# Product cards: the Dify answer may end with a fenced block
#   ```cards
#   [{"name": "...", "code": "...", "spec": "...", "url": "https://...", "image": "https://...jpg"}]
#   ```
# which is removed from the text and sent as a LINE Flex carousel.
_CARDS_RE = re.compile(r"```\s*cards\s*\n(.*?)```", re.S | re.I)
_MAX_CARDS = 10


def _https(u) -> str:
    u = (u or "").strip() if isinstance(u, str) else ""
    return u if u.startswith("https://") and len(u) <= 1000 else ""


_CARD_SIZES = ("nano", "micro", "deca", "hecto", "kilo", "mega", "giga")


def _card_bubble(item: dict, button_label: str, size: str = "nano",
                 show_spec: bool = False, show_button: bool = False) -> dict:
    size = size if size in _CARD_SIZES else "nano"
    small = size in ("nano", "micro", "deca")
    name = str(item.get("name") or "").strip()[:100] or "-"
    code = str(item.get("code") or "").strip()[:60]
    spec = str(item.get("spec") or "").strip()[:200]
    url = _https(item.get("url"))
    image = _https(item.get("image"))
    # name: one line, LINE cuts with "..." when longer
    body = [{"type": "text", "text": name, "weight": "bold", "size": "xs" if small else "md", "wrap": False}]
    if code:
        body.append({"type": "text", "text": code, "size": "xxs", "color": "#888888", "wrap": False})
    if show_spec and spec:
        body.append({"type": "text", "text": spec, "size": "xxs" if small else "sm", "color": "#555555",
                     "wrap": True, "maxLines": 3, "margin": "sm"})
    body_box = {"type": "box", "layout": "vertical", "spacing": "xs", "contents": body,
                "paddingAll": "10px" if small else "16px"}
    if url:
        body_box["action"] = {"type": "uri", "uri": url}  # whole card is tappable
    bubble = {"type": "bubble", "size": size, "body": body_box}
    if image:
        bubble["hero"] = {"type": "image", "url": image, "size": "full", "aspectRatio": "1:1" if small else "20:13",
                          "aspectMode": "cover"}
        if url:
            bubble["hero"]["action"] = {"type": "uri", "uri": url}
    if show_button and url:
        bubble["footer"] = {"type": "box", "layout": "vertical", "paddingAll": "8px" if small else "12px",
                            "contents": [{"type": "button", "style": "primary", "height": "sm", "color": "#06C755",
                                          "action": {"type": "uri", "label": (button_label or "View")[:40], "uri": url}}]}
    return bubble


def _more_bubble(label: str, text: str, size: str) -> dict:
    size = size if size in _CARD_SIZES else "nano"
    return {"type": "bubble", "size": size,
            "body": {"type": "box", "layout": "vertical", "justifyContent": "center", "alignItems": "center",
                     "spacing": "sm", "paddingAll": "10px",
                     "action": {"type": "message", "label": label[:40], "text": text[:300]},
                     "contents": [
                         {"type": "text", "text": "\u203a", "size": "3xl", "color": "#06C755", "align": "center"},
                         {"type": "text", "text": label[:40], "size": "sm", "weight": "bold", "color": "#06C755",
                          "align": "center", "wrap": True}]}}


_OVERLAY_HEIGHT = {"nano": "160px", "micro": "213px", "deca": "293px", "hecto": "320px", "kilo": "347px",
                   "mega": "400px", "giga": "667px"}


def _overlay_bubble(item: dict, size: str = "nano") -> dict:
    """Photo overlay card: full-bleed 3:4 photo, dark bar at the bottom with name + code · gsm."""
    size = size if size in _CARD_SIZES else "nano"
    small = size in ("nano", "micro", "deca")
    name = str(item.get("name") or "").strip()[:100] or "-"
    code = str(item.get("code") or "").strip()[:60]
    gsm = str(item.get("gsm") or "").strip()[:30]
    sub = " · ".join(x for x in (code, gsm) if x) or " "
    url = _https(item.get("url"))
    image = _https(item.get("image"))
    bar = {"type": "box", "layout": "vertical", "position": "absolute", "offsetBottom": "0px",
           "offsetStart": "0px", "offsetEnd": "0px", "backgroundColor": "#111418B8", "spacing": "xs",
           "paddingAll": "8px" if small else "12px",
           "contents": [{"type": "text", "text": name, "size": "xs" if small else "md", "weight": "bold",
                         "color": "#FFFFFF", "wrap": False},
                        {"type": "text", "text": sub, "size": "xxs" if small else "xs", "color": "#D5DAE1",
                         "wrap": False}]}
    if image:
        photo = {"type": "image", "url": image, "size": "full", "aspectRatio": "3:4", "aspectMode": "cover"}
    else:
        photo = {"type": "box", "layout": "vertical", "height": _OVERLAY_HEIGHT[size], "backgroundColor": "#4B5058",
                 "contents": [{"type": "filler"}]}
    body = {"type": "box", "layout": "vertical", "paddingAll": "0px", "contents": [photo, bar]}
    if url:
        body["action"] = {"type": "uri", "uri": url}
    return {"type": "bubble", "size": size, "body": body,
            "styles": {"body": {"backgroundColor": "#1E2329"}}}


def _overlay_more_bubble(label: str, text: str, size: str) -> dict:
    """Dark More card with a green round arrow, same height as the photo cards."""
    size = size if size in _CARD_SIZES else "nano"
    circle = {"type": "box", "layout": "vertical", "width": "40px", "height": "40px", "cornerRadius": "20px",
              "backgroundColor": "#06C755", "justifyContent": "center", "alignItems": "center",
              "contents": [{"type": "text", "text": "\u203a", "size": "xl", "weight": "bold", "color": "#FFFFFF",
                            "align": "center"}]}
    return {"type": "bubble", "size": size,
            "styles": {"body": {"backgroundColor": "#1E2329"}},
            "body": {"type": "box", "layout": "vertical", "height": _OVERLAY_HEIGHT[size], "paddingAll": "10px",
                     "justifyContent": "center", "alignItems": "center", "spacing": "md",
                     "action": {"type": "message", "label": label[:40], "text": text[:300]},
                     "contents": [circle,
                                  {"type": "text", "text": label[:40], "size": "sm", "weight": "bold",
                                   "color": "#FFFFFF", "align": "center", "wrap": True}]}}


def _list_bubble(items: list, title: str, label: str, more_label: str, more_text: str) -> dict:
    """One mega bubble: header + one row per product (thumb, name, code · gsm) + optional More button."""
    rows = []
    for idx, it in enumerate(items):
        name = str(it.get("name") or "").strip()[:100] or "-"
        code = str(it.get("code") or "").strip()[:60]
        gsm = str(it.get("gsm") or "").strip()[:30]
        sub = " · ".join(x for x in (code, gsm) if x) or " "
        url = _https(it.get("url"))
        image = _https(it.get("image"))
        thumb = {"type": "box", "layout": "vertical", "width": "48px", "height": "48px", "cornerRadius": "10px",
                 "backgroundColor": "#EEF1F5", "flex": 0,
                 "contents": ([{"type": "image", "url": image, "size": "full", "aspectMode": "cover",
                                "aspectRatio": "1:1"}] if image else [{"type": "filler"}])}
        row = {"type": "box", "layout": "horizontal", "spacing": "md", "alignItems": "center",
               "paddingTop": "8px", "paddingBottom": "8px", "paddingStart": "14px", "paddingEnd": "14px",
               "contents": [thumb,
                            {"type": "box", "layout": "vertical", "flex": 1, "spacing": "xs", "contents": [
                                {"type": "text", "text": name, "size": "sm", "weight": "bold", "wrap": False,
                                 "color": "#1E2329"},
                                {"type": "text", "text": sub, "size": "xs", "color": "#6B7280", "wrap": False}]},
                            {"type": "text", "text": "\u203a", "size": "lg", "color": "#9AA1AB", "flex": 0}]}
        if url:
            row["action"] = {"type": "uri", "uri": url}
        if idx:
            rows.append({"type": "separator", "color": "#EEF0F3"})
        rows.append(row)
    header = [{"type": "text", "text": (label or "").replace("{count}", str(len(items)))[:60] or " ",
               "size": "xxs", "weight": "bold", "color": "#06A84A"}]
    if title:
        header.append({"type": "text", "text": title[:60], "size": "md", "weight": "bold", "color": "#1E2329",
                       "wrap": False})
    bubble = {"type": "bubble", "size": "mega",
              "header": {"type": "box", "layout": "vertical", "spacing": "xs", "paddingAll": "14px",
                         "paddingBottom": "8px", "contents": header},
              "body": {"type": "box", "layout": "vertical", "paddingAll": "0px", "contents": rows}}
    if more_label and more_text:
        bubble["footer"] = {"type": "box", "layout": "vertical", "paddingAll": "12px", "contents": [
            {"type": "button", "style": "primary", "height": "sm", "color": "#06C755",
             "action": {"type": "message", "label": more_label[:40], "text": more_text[:300]}}]}
    return bubble


def extract_cards(answer: str, button_label: str = "View", size: str = "nano",
                  show_spec: bool = False, show_button: bool = False,
                  more_label: str = "More", more_message: str = "More: {query}",
                  template: str = "carousel", list_label: str = "Recommended · {count}"):
    """Return (answer_without_cards_block, flex_carousel_message_or_None).

    Block content: a JSON list of items, or {"items": [...], "more": "<query for more results>"}.
    When "more" is given and more_label is not empty, a last bubble is added that sends
    more_message (with {query} replaced) as the user's message.
    """
    m = _CARDS_RE.search(answer or "")
    if not m:
        return answer, None
    rest = (answer[:m.start()] + answer[m.end():]).strip()
    try:
        data = json.loads(m.group(1).strip())
    except Exception as e:
        logger.warning("cards block is not valid JSON, sending as text: %s", e)
        return rest, None
    more = ""
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        items = data["items"]
        more = str(data.get("more") or "").strip()[:200]
    elif isinstance(data, dict):
        items = [data]
    else:
        items = data
    if not isinstance(items, list):
        return rest, None
    items = [i for i in items[:_MAX_CARDS] if isinstance(i, dict)]
    if not items:
        return rest, None
    names = ", ".join(str(i.get("name") or "") for i in items)
    alt = ("Products: " + names)[:400]
    if template == "list":
        more_text = (more_message or "{query}").replace("{query}", more) if more else ""
        return rest, {"type": "flex", "altText": alt,
                      "contents": _list_bubble(items, more, list_label, more_label, more_text)}
    if template == "overlay":
        bubbles = [_overlay_bubble(i, size) for i in items]
        if more and more_label:
            bubbles.append(_overlay_more_bubble(more_label, (more_message or "{query}").replace("{query}", more),
                                                size))
        return rest, {"type": "flex", "altText": alt, "contents": {"type": "carousel", "contents": bubbles}}
    bubbles = [_card_bubble(i, button_label, size, show_spec, show_button) for i in items]
    if more and more_label:
        bubbles.append(_more_bubble(more_label, (more_message or "{query}").replace("{query}", more), size))
    return rest, {"type": "flex", "altText": alt, "contents": {"type": "carousel", "contents": bubbles}}


_THINK_RE = re.compile(r"<think(?:ing)?>.*?</think(?:ing)?>", re.S | re.I)


def strip_thinking(answer: str) -> str:
    """Remove the <think>...</think> reasoning that reasoning models (e.g. DeepSeek) put in the answer, so the user does not see it."""
    answer = _THINK_RE.sub("", answer or "")
    # Only the closing tag is left (Dify cut off the opening tag): keep what comes after the tag
    m = re.search(r"</think(?:ing)?>", answer, re.I)
    if m:
        answer = answer[m.end():]
    # Only an opening tag with no closing tag (answer was cut off): it is all reasoning, send nothing
    m = re.search(r"<think(?:ing)?>", answer, re.I)
    if m:
        answer = answer[:m.start()]
    return answer.strip()


def build_messages(answer: str, use_flex: bool, card_button_label: str = "View", card_size: str = "nano",
                   card_show_spec: bool = False, card_show_button: bool = False,
                   card_more_label: str = "More", card_more_message: str = "More: {query}",
                   card_template: str = "carousel", card_list_label: str = "Recommended · {count}") -> List[dict]:
    """
    Convert the Dify answer into a message list that can be sent to LINE as is (at most 5 messages).

    Args:
        answer: Dify's answer (Markdown)
        use_flex: whether to convert Markdown to FlexMessage
    """
    answer = strip_thinking(answer)
    answer, cards = extract_cards(answer, card_button_label, card_size, card_show_spec, card_show_button,
                                  card_more_label, card_more_message, card_template, card_list_label)
    image_urls = _IMAGE_RE.findall(answer)
    text = _IMAGE_RE.sub("", answer).strip()

    messages: List[dict] = []
    if text:
        flex = None
        if use_flex and _RICH_RE.search(text):
            try:
                flex = MdFlexFormatHelper().md_to_flex(text)
            except Exception as e:
                logger.warning("FlexMessage conversion failed, falling back to text: %s", e)
        if flex:
            messages.append({"type": "flex", "altText": text[:400], "contents": flex})
        else:
            messages.extend(text_message(chunk) for chunk in split_text(text))

    if cards:
        # keep room for the carousel: text first, then cards
        messages = messages[:LINE_MAX_MESSAGES - 1]
        messages.append(cards)

    for url in image_urls:
        if len(messages) >= LINE_MAX_MESSAGES:
            break
        messages.append(image_message(url))

    if not messages:
        messages.append(text_message("(empty response)"))
    return messages[:LINE_MAX_MESSAGES]


class MdFlexFormatHelper:
    """
    Convert markdown text to a LINE Flex Message JSON structure
    """

    def __init__(self):
        self.md = MarkdownIt()
        logger.debug("MdFlexFormatHelper initialized")

    def md_to_flex(self, md_text: str) -> dict:
        """Convert markdown text to a LINE Flex Message JSON structure

        Args:
            md_text: Markdown text to convert

        Returns:
            A dictionary representing a LINE Flex Bubble container
        """
        logger.debug(f"Parsing markdown: {md_text[:100]}...")

        # Process tables first with a custom approach
        has_table = '|' in md_text and re.search(r'\|.*\|.*\|', md_text)
        table_contents = []

        if has_table:
            logger.debug("Table detected, processing table format")
            # Extract table rows
            table_rows = []
            current_table = []
            in_table = False

            for line in md_text.split('\n'):
                if '|' in line and not line.strip().startswith('```'):
                    if not in_table:
                        in_table = True
                    current_table.append(line)
                elif in_table:
                    # Table ended
                    if current_table:
                        table_rows.append(current_table)
                        current_table = []
                    in_table = False

            # Add any remaining table
            if current_table:
                table_rows.append(current_table)

            # Process each table
            for table in table_rows:
                if len(table) < 2:  # Need at least header and separator
                    continue

                # Process header row
                header_cells = [cell.strip()
                                for cell in table[0].split('|') if cell.strip()]

                # Check if second row is separator (---|---)
                is_separator = all(
                    '-' in cell for cell in table[1].split('|') if cell.strip())
                start_idx = 2 if is_separator else 1

                # Create table component with border
                table_component = {
                    "type": "box",
                    "layout": "vertical",
                    "margin": "md",
                    "spacing": "none",  # Remove spacing between rows for grid effect
                    "borderColor": "#CCCCCC",
                    "borderWidth": "1px",
                    "cornerRadius": "md",
                    "contents": []
                }

                # Add header row
                header_row = {
                    "type": "box",
                    "layout": "horizontal",
                    "contents": [],
                    "backgroundColor": "#EEEEEE",
                    "paddingAll": "sm",  # Smaller padding
                    "borderColor": "#CCCCCC",
                    "borderWidth": "1px"
                }

                # Create header cells
                for cell in header_cells:
                    header_row["contents"].append({
                        "type": "box",
                        "layout": "vertical",
                        "contents": [{
                            "type": "text",
                            "text": cell,
                            "weight": "bold",
                            "size": "xs",  # Smaller text
                            "align": "start",  # Left align
                            "wrap": True
                        }],
                        "paddingAll": "sm",
                        "width": f"{100/len(header_cells)}%",
                        "borderColor": "#CCCCCC",
                        "borderWidth": "1px"
                    })

                table_component["contents"].append(header_row)

                # Add data rows
                for row_idx in range(start_idx, len(table)):
                    row = table[row_idx]
                    cells = [cell.strip()
                             for cell in row.split('|') if cell.strip()]

                    if not cells:
                        continue

                    data_row = {
                        "type": "box",
                        "layout": "horizontal",
                        "contents": [],
                        "paddingAll": "xs",  # Smaller padding
                        "backgroundColor": "#FFFFFF" if row_idx % 2 == 0 else "#F8F8F8",
                        "borderColor": "#CCCCCC",
                        "borderWidth": "1px"
                    }

                    # Create cells with same width as headers for alignment
                    for idx, cell in enumerate(cells):
                        if idx >= len(header_cells):
                            break  # Skip extra cells

                        # Process cell content for bold and other formatting
                        cell_text = cell
                        weight = "regular"

                        # Handle bold text with ** or __
                        if re.search(r'\*\*(.*?)\*\*', cell) or re.search(r'__(.*?)__', cell):
                            # Extract bold text
                            bold_matches = re.findall(
                                r'\*\*(.*?)\*\*|__(.*?)__', cell)
                            for match in bold_matches:
                                bold_text = match[0] if match[0] else match[1]
                                cell_text = cell_text.replace(
                                    f"**{bold_text}**", bold_text)
                                cell_text = cell_text.replace(
                                    f"__{bold_text}__", bold_text)
                            weight = "bold"

                        # Create cell with border
                        data_row["contents"].append({
                            "type": "box",
                            "layout": "vertical",
                            "contents": [{
                                "type": "text",
                                "text": cell_text,
                                "size": "xs",  # Smaller text
                                "align": "start",  # Left align
                                "wrap": True,
                                "weight": weight
                            }],
                            "paddingAll": "sm",
                            "width": f"{100/len(header_cells)}%",
                            "borderColor": "#CCCCCC",
                            "borderWidth": "1px"
                        })

                    # Add empty cells if needed to match header count
                    while len(data_row["contents"]) < len(header_cells):
                        data_row["contents"].append({
                            "type": "box",
                            "layout": "vertical",
                            "contents": [{
                                "type": "text",
                                "text": " ",
                                "size": "xs",
                                "align": "start"
                            }],
                            "paddingAll": "sm",
                            "width": f"{100/len(header_cells)}%",
                            "borderColor": "#CCCCCC",
                            "borderWidth": "1px"
                        })

                    table_component["contents"].append(data_row)

                table_contents.append(table_component)

        # Process the rest of the markdown
        non_table_content = md_text
        if has_table:
            # Remove table content from markdown text
            for line in md_text.split('\n'):
                if '|' in line and not line.strip().startswith('```'):
                    non_table_content = non_table_content.replace(line, '')

        # Extract images first
        image_components = []
        image_pattern = r'!\[(.*?)\]\((.*?)\)'

        # Find all image references and create image components
        for match in re.finditer(image_pattern, non_table_content):
            alt_text = match.group(1)
            image_url = match.group(2)
            logger.debug(f"Found image: {alt_text}, URL: {image_url}")

            # Create image component
            image_components.append({
                "type": "image",
                "url": image_url,
                "size": "full",
                "aspectMode": "fit",
                "aspectRatio": "1:1",
                "margin": "md"
            })

            # Remove the image markdown from the text to avoid duplication
            non_table_content = non_table_content.replace(
                f"![{alt_text}]({image_url})", "")

        # Create components for the flex message
        body_contents = []

        # Process headings and paragraphs
        for line in non_table_content.split('\n'):
            line = line.strip()
            if not line:
                continue

            # Handle headings
            heading_match = re.match(r'^(#+)\s+(.+)$', line)
            if heading_match:
                level = len(heading_match.group(1))
                text = heading_match.group(2)

                size = "xl" if level <= 2 else "lg" if level == 3 else "md"

                body_contents.append({
                    "type": "text",
                    "text": text,
                    "weight": "bold",
                    "size": size,
                    "margin": "md",
                    "wrap": True
                })
                continue

            # Skip empty lines after image removal
            if not line.strip():
                continue

            # Handle bold text in paragraphs
            if '**' in line or '__' in line:
                # We'll handle this as a special text with spans
                text_component = {
                    "type": "text",
                    "text": line,  # Fallback text
                    "wrap": True,
                    "size": "md"
                }

                # Try to create spans for bold text
                spans = []
                bold_pattern = r'\*\*(.*?)\*\*|__(.*?)__'
                last_end = 0
                has_bold = False

                for match in re.finditer(bold_pattern, line):
                    has_bold = True
                    bold_text = match.group(1) if match.group(
                        1) else match.group(2)
                    start = match.start()
                    end = match.end()

                    # Add non-bold text before this match
                    if start > last_end:
                        spans.append({
                            "type": "span",
                            "text": line[last_end:start],
                            "size": "md"
                        })

                    # Add bold text
                    spans.append({
                        "type": "span",
                        "text": bold_text,
                        "weight": "bold",
                        "size": "md"
                    })

                    last_end = end

                # Add any remaining text
                if last_end < len(line):
                    spans.append({
                        "type": "span",
                        "text": line[last_end:],
                        "size": "md"
                    })

                if has_bold and spans:
                    text_component["contents"] = spans

                body_contents.append(text_component)
            elif line and not line.startswith('|'):
                # Regular paragraph
                body_contents.append({
                    "type": "text",
                    "text": line,
                    "wrap": True,
                    "size": "md"
                })

        # Add image components
        body_contents.extend(image_components)

        # Add table contents after processing the rest
        body_contents.extend(table_contents)

        # Create the bubble container structure
        bubble = {
            "type": "bubble",
            "size": "giga",
            "body": {
                "type": "box",
                "layout": "vertical",
                "contents": body_contents,
                "spacing": "md",
                "paddingAll": "xl"
            }
        }

        logger.debug(f"Created bubble with {len(body_contents)} components")
        return bubble
