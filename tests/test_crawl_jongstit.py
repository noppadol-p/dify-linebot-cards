"""
scripts/crawl_jongstit.py 的測試（不連網）：商品頁解析、重量單位修正、圖片網址編碼、
文章 HTML 轉文字（表格一列一行、略過目錄）、每次執行先清掉舊資料。
"""
from scripts import crawl_jongstit as cj

PRODUCT = """
<meta property="og:image" content="https://www.jongstit.com/th/images/og-8691-19162.webp">
<div class="col-lg-6 col-md-6 pinfo"><div class="col-md-12 px-0"><h1>
 ผ้าริบ | R106-BB4227 </h1>
<div class="desc"><p class="sort">ผ้าริบ (RIB) นุ่มลื่น</p></div>
<div class="small-spec"><ul>
<li><label>รหัสสินค้า</label><span> R106-BB4227 </span></li>
<li><label>วัสดุผ้า</label><span>100% Polyester</span></li>
<li><label>น้ำหนักผ้า</label><span>234 Kg (ปรับได้)</span></li>
</ul></div>
<div class="tag_bytype"><ul class="pipe"><li><a href="/th/fabric/circular-knit-fabric" title="x">ผ้าถัก Circular Knit</a></li></ul>
<ul class="pipe"><li><a href="/th/fabric/app/ผ้าสำหรับทำชุดกีฬา" title="y">ผ้าสำหรับทำ ชุดกีฬา</a></li></ul></div>
</div></div>
<img src="/th/images/ผ้าริบ-r106-bb4227+fabric+19162x800.webp" alt="">
"""


def test_parse_product():
    p = cj.parse_product(PRODUCT, "https://www.jongstit.com/th/product/rib-fabric-r106-bb4227")
    assert (p.code, p.name) == ("R106-BB4227", "ผ้าริบ")
    assert p.specs["น้ำหนักผ้า"] == "234 GSM (ปรับได้)" and p.gsm == "234 gsm"
    assert p.fabric_types == ["ผ้าถัก Circular Knit"] and p.fabric_slug == "circular-knit-fabric"
    assert p.applications == ["ผ้าสำหรับทำ ชุดกีฬา"]
    # 卡片用 og 圖片的 .jpg 版本（LINE 不支援 WebP）
    assert p.image == "https://www.jongstit.com/th/images/og-8691-19162.jpg"


def test_to_lang_and_slug():
    assert cj.to_lang("https://web.jongstit.local/en/product/x") == "https://dev.jongstit.com/th/product/x"
    assert cj.to_lang("https://www.jongstit.com/en") == "https://dev.jongstit.com/th"
    assert cj.slug("ผ้าถัก Circular Knit") == "circular-knit"
    assert cj.slug("ผ้า") == "other"


def test_html_to_text_tables_lists_and_toc():
    frag = ('<div class="toc_container"><ul><li>สารบัญ</li></ul></div><h2>หัวข้อ</h2><ul><li>ข้อหนึ่ง</li></ul>'
            '<table><tr><td><p>ประเภท</p></td><td><p>จุดเด่น</p></td></tr>'
            '<tr><td><p>เสื้อ</p></td><td><p>ใส่สบาย</p></td></tr></table><p>-----</p><p>Q: ซักได้ไหม?</p>')
    t = cj.html_to_text(frag)
    assert "สารบัญ" not in t
    assert "## หัวข้อ" in t and "- ข้อหนึ่ง" in t
    assert "| ประเภท | จุดเด่น |\n| เสื้อ | ใส่สบาย |" in t
    assert "-----" not in t and "Q: ซักได้ไหม?" in t


def test_contact_from_footer():
    page = "SHARE THIS <b>Group</b> : BG90 Email : support@x.com Tel : 087-386-8888 , 062-718-2228 Line ID : abc Related Products"
    c = cj.parse_contact(page)
    assert c == {"Group": "BG90", "Email": "support@x.com", "Tel": "087-386-8888 , 062-718-2228", "Line ID": "abc"}


def test_write_all_clears_old_data(tmp_path, monkeypatch):
    monkeypatch.setattr(cj, "OUT", tmp_path / "jongstit")
    stale = tmp_path / "jongstit" / "products" / "old-file.md"
    stale.parent.mkdir(parents=True)
    stale.write_text("old", encoding="utf-8")
    p = cj.parse_product(PRODUCT, "https://www.jongstit.com/th/product/rib-fabric-r106-bb4227")
    counts = cj.write_all([p], [], [], [], [], {"Email": "a@b.c"})
    assert not stale.exists()
    md = (tmp_path / "jongstit" / "products" / "circular-knit-fabric.md").read_text(encoding="utf-8")
    assert "## ผ้าริบ | R106-BB4227" in md and "ลิงก์สินค้า: https://" in md
    assert counts["products"] == 1


def test_parse_product_code_at_end_of_title():
    page = ('<div class="col-lg-6 col-md-6 pinfo"><h1> ผ้าบัวบัว สีน้ำตาล GT368M0530N60 </h1></div>'
            '<li><label>น้ำหนักผ้า</label><span>300 GSM</span></li>')
    p = cj.parse_product(page, "https://dev.jongstit.com/th/product/x")
    assert (p.name, p.code) == ("ผ้าบัวบัว สีน้ำตาล", "GT368M0530N60")


def test_tag_products_adds_category_names():
    p = cj.parse_product(PRODUCT, "https://dev.jongstit.com/th/product/rib-fabric-r106-bb4227")
    fabric = [{"title": "ผ้าถักวงกลม", "url": "https://x/th/fabric/circular-knit", "products": ["rib-fabric-r106-bb4227"]},
              {"title": "ผ้าริบ", "url": "https://x/th/fabric/circular-knit/rib", "products": ["rib-fabric-r106-bb4227"]},
              {"title": "ผ้าเกล็ดปลา", "url": "https://x/th/fabric/circular-knit/ft", "products": ["other"]}]
    apps = [{"title": "สินค้าทั้งหมด", "url": "https://x/th/fabric/app/all", "products": ["rib-fabric-r106-bb4227"]},
            {"title": "ชุดวิ่ง", "url": "https://x/th/fabric/app/run", "products": ["rib-fabric-r106-bb4227"]}]
    cj.tag_products([p], fabric, apps)
    assert p.categories == ["ผ้าถักวงกลม", "ผ้าริบ"]
    assert p.applications == ["ผ้าสำหรับทำ ชุดกีฬา", "ชุดวิ่ง"]
    assert "หมวดสินค้า: ผ้าถักวงกลม, ผ้าริบ" in cj.product_block(p)


def test_product_slugs_from_category_page():
    page = '<a href="/th/product/a-1">x</a><a href="/th/product/b-2?x=1">y</a><a href="/th/product/a-1">x</a>'
    assert cj.product_slugs(page) == ["a-1", "b-2"]
