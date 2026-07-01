from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
DOCX_PATH = ROOT / "docs" / "现场布置与测试手册.docx"
IMAGE_PATH = ROOT / "docs" / "target_layout_embedded.png"


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_run_font(run, size: int | None = None, bold: bool | None = None, color: str | None = None) -> None:
    run.font.name = "SimSun"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "SimSun")
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)


def add_heading(document: Document, text: str, level: int) -> None:
    paragraph = document.add_heading(level=level)
    run = paragraph.add_run(text)
    set_run_font(run, size=18 if level == 1 else 14, bold=True)


def add_paragraph(document: Document, text: str = "", style: str | None = None) -> None:
    paragraph = document.add_paragraph(style=style)
    run = paragraph.add_run(text)
    set_run_font(run, size=10)


def add_bullets(document: Document, items: list[str]) -> None:
    for item in items:
        add_paragraph(document, item, style="List Bullet")


def add_numbered(document: Document, items: list[str]) -> None:
    for item in items:
        add_paragraph(document, item, style="List Number")


def add_code(document: Document, text: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.left_indent = Inches(0.25)
    run = paragraph.add_run(text)
    run.font.name = "Consolas"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
    run.font.size = Pt(9)


def draw_target_layout(path: Path) -> None:
    width, height = 1400, 980
    image = Image.new("RGB", (width, height), "#f7f7f2")
    draw = ImageDraw.Draw(image)

    try:
        font_title = ImageFont.truetype("DejaVuSans-Bold.ttf", 38)
        font_subtitle = ImageFont.truetype("DejaVuSans.ttf", 22)
        font_label = ImageFont.truetype("DejaVuSans-Bold.ttf", 26)
        font_text = ImageFont.truetype("DejaVuSans.ttf", 20)
    except OSError:
        font_title = font_subtitle = font_label = font_text = ImageFont.load_default()

    draw.text((width / 2, 48), "Field Target Layout", fill="#202020", font=font_title, anchor="mm")
    draw.text(
        (width / 2, 92),
        "P1-P8 placed around the outer edge; measured objects stay inside the center area.",
        fill="#555555",
        font=font_subtitle,
        anchor="mm",
    )

    frame_x, frame_y = 130, 145
    frame_w, frame_h = 960, 768
    draw.rectangle((frame_x, frame_y, frame_x + frame_w, frame_y + frame_h), fill="#eef4f8", outline="#222222", width=5)
    draw.rectangle(
        (frame_x + 250, frame_y + 205, frame_x + 710, frame_y + 565),
        fill="#ffffff",
        outline="#4d7c8a",
        width=3,
    )
    draw.text((frame_x + 480, frame_y + 365), "Measurement Area", fill="#315f6c", font=font_label, anchor="mm")
    draw.text((frame_x + 480, frame_y + 402), "Object pixels are measured here", fill="#315f6c", font=font_text, anchor="mm")

    # Region guide lines.
    for x in (frame_x + 240, frame_x + 720):
        draw.line((x, frame_y, x, frame_y + frame_h), fill="#8a8a8a", width=2)
    for y in (frame_y + 192, frame_y + 576):
        draw.line((frame_x, y, frame_x + frame_w, y), fill="#8a8a8a", width=2)

    targets = {
        "P1": (frame_x + 60, frame_y + 60, "#e4572e"),
        "P2": (frame_x + 480, frame_y + 55, "#2e86ab"),
        "P3": (frame_x + 900, frame_y + 60, "#e4572e"),
        "P4": (frame_x + 905, frame_y + 384, "#2e86ab"),
        "P5": (frame_x + 900, frame_y + 708, "#e4572e"),
        "P6": (frame_x + 480, frame_y + 713, "#2e86ab"),
        "P7": (frame_x + 60, frame_y + 708, "#e4572e"),
        "P8": (frame_x + 55, frame_y + 384, "#2e86ab"),
    }
    for label, (x, y, color) in targets.items():
        draw.ellipse((x - 38, y - 38, x + 38, y + 38), fill=color, outline="#ffffff", width=4)
        draw.text((x, y + 1), label, fill="#ffffff", font=font_label, anchor="mm")

    notes_x = 1130
    draw.text((notes_x, 190), "Field Notes", fill="#202020", font=font_label)
    notes = [
        "1. Label P1-P8 clockwise",
        "2. Measure target centers",
        "3. Surround the work area",
        "4. Keep 20-40 px from border",
        "5. Rebuild after camera moves",
    ]
    y = 245
    for note in notes:
        draw.text((notes_x, y), note, fill="#333333", font=font_text)
        y += 48

    draw.text(
        (frame_x + frame_w / 2, frame_y + frame_h + 38),
        "Image coordinate origin is top-left. x increases right, y increases downward.",
        fill="#555555",
        font=font_text,
        anchor="mm",
    )
    image.save(path)


def add_target_table(document: Document) -> None:
    table = document.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    headers = ["编号", "位置", "现场说明"]
    for cell, header in zip(table.rows[0].cells, headers):
        cell.text = header
        set_cell_shading(cell, "D9EAF7")
    rows = [
        ("P1", "左上角", "靠近左上边缘"),
        ("P2", "上边中点", "靠近上边缘中部"),
        ("P3", "右上角", "靠近右上边缘"),
        ("P4", "右边中点", "靠近右边缘中部"),
        ("P5", "右下角", "靠近右下边缘"),
        ("P6", "下边中点", "靠近下边缘中部"),
        ("P7", "左下角", "靠近左下边缘"),
        ("P8", "左边中点", "靠近左边缘中部"),
    ]
    for row in rows:
        cells = table.add_row().cells
        for cell, value in zip(cells, row):
            cell.text = value


def build_docx() -> None:
    draw_target_layout(IMAGE_PATH)

    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("现场布置与测试手册")
    set_run_font(run, size=24, bold=True)
    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run("MOT 靶标像素自动获取与 GPS 定位接口操作指南")
    set_run_font(run, size=12, color="555555")

    add_heading(document, "1. 系统目标", 1)
    add_paragraph(document, "本系统用于把图像中的像素坐标转换为 GPS 经纬度。现场先布置 8 个已知 GPS 靶标，MOT 程序自动获取靶标像素坐标，桥接程序生成 calibration.json。之后输入任意待测物体像素坐标，即可输出 GPS。")
    add_paragraph(document, "当前模型采用平面单应性，适合靶标和待测物体处于同一近似地面平面的场景。")

    add_heading(document, "2. 靶标布置规范", 1)
    add_paragraph(document, "使用 8 个靶标，放在视场外侧边缘，围住中间待测区域。编号顺序固定为顺时针。")
    document.add_picture(str(IMAGE_PATH), width=Inches(6.6))
    document.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_target_table(document)
    add_bullets(
        document,
        [
            "靶标要围住待测区域，不能全部放在一侧。",
            "靶标不要贴到图像最边缘，建议离边界保留 20-40 像素。",
            "靶标之间要明显分开，避免 MOT 把两个靶标合并成一个目标。",
            "靶标中心点应清晰可见，避免遮挡、反光过曝或落在图像角标区域。",
            "现场记录时，必须保持 P1-P8 的编号和实际摆放位置一致。",
        ],
    )

    add_heading(document, "3. 现场 GPS 记录", 1)
    add_paragraph(document, "填写 templates/calibration_targets.csv。经纬度必须使用 WGS84 十进制度。")
    add_code(document, "target_id,region,lon,lat,height_m\nP1,P1,122.104381,29.8680679,0\nP2,P2,122.1043359,29.8681058,0")
    add_bullets(
        document,
        [
            "target_id：靶标编号，固定为 P1 到 P8。",
            "region：视场区域，固定为 P1 到 P8，建议与 target_id 保持一致。",
            "lon：经度；lat：纬度；height_m：靶标高度，未知时填写 0。",
            "测量靶标中心点，不要测靶标边缘。",
            "如果 GPS 设备支持平均测量，建议每个点稳定后取平均值。",
        ],
    )

    add_heading(document, "4. MOT 输出检查", 1)
    add_paragraph(document, "MOT 程序应输出 tracks CSV，例如 MOT/outputs/auto_init_tracks.csv。CSV 至少需要包含以下列：")
    add_code(document, "frame_idx,time_s,track_id,x,y,state")
    add_bullets(
        document,
        [
            "x,y 是原始图像像素坐标，左上角为 (0,0)。",
            "每个靶标应有一个稳定 track_id。",
            "同一个靶标的 x,y 在多帧内应基本稳定。",
            "如果某个靶标没有轨迹，先调整靶标可见性或 MOT 参数。",
        ],
    )

    add_heading(document, "5. 生成标定文件", 1)
    add_code(
        document,
        "python3 mot_geo_bridge.py build \\\n"
        "  --targets templates/calibration_targets.csv \\\n"
        "  --tracks MOT/outputs/auto_init_tracks.csv \\\n"
        "  --out calibration.json \\\n"
        "  --image-width 640 \\\n"
        "  --image-height 512",
    )
    add_bullets(
        document,
        [
            "control_points 应为 8。",
            "mean_plane_error_m 越小越好。",
            "max_plane_error_m 如果明显大于其他点，应检查对应靶标 GPS 或像素识别。",
        ],
    )

    add_heading(document, "6. 查询单个像素点 GPS", 1)
    add_code(document, "python3 mot_geo_bridge.py query --calibration calibration.json --x 293 --y 250")
    add_paragraph(document, "输出示例：")
    add_code(document, "lat=29.8675961909\nlon=122.1046277488\nheight_m=0.000")
    add_paragraph(document, "如果待测物体高度不是地面，可增加 --height 参数；高度差较大时定位误差会增加。")

    add_heading(document, "7. 批量转换 MOT 轨迹", 1)
    add_code(
        document,
        "python3 mot_geo_bridge.py annotate-tracks \\\n"
        "  --calibration calibration.json \\\n"
        "  --tracks MOT/outputs/tracks.csv \\\n"
        "  --out MOT/outputs/tracks_geo.csv",
    )
    add_paragraph(document, "输出文件会追加 lat、lon、height_m 三列，可用于地图显示、结果回放或轨迹分析。")

    add_heading(document, "8. 现场测试流程", 1)
    add_numbered(
        document,
        [
            "按示意图摆放 P1-P8。",
            "测量并填写 templates/calibration_targets.csv。",
            "运行 MOT，检查靶标是否全部被跟踪。",
            "运行 build 生成 calibration.json。",
            "选择一个已知 GPS 的靶标像素，用 query 测试输出是否接近真实值。",
            "输入待测物体像素点，记录输出 GPS。",
            "保存 calibration.json、靶标 CSV、MOT tracks CSV 和现场照片。",
        ],
    )

    add_heading(document, "9. 常见问题", 1)
    add_paragraph(document, "build 报缺少区域：检查对应靶标是否在画面中、是否太暗或被遮挡、MOT 是否输出对应轨迹。")
    add_paragraph(document, "误差明显偏大：优先检查 P1-P8 编号、经纬度是否填反、是否使用 WGS84 十进制度、MOT 是否误检非靶标热点、靶标是否围住待测区域。")
    add_paragraph(document, "query 输出偏移：确认输入的是原始图像坐标；确认 calibration.json 来自同一架次、同一视角、同一图像尺寸；无人机移动或云台角度变化后需要重新标定。")

    add_heading(document, "10. 交付文件清单", 1)
    add_bullets(
        document,
        [
            "本次填写后的 calibration_targets.csv。",
            "calibration.json。",
            "MOT 输入视频。",
            "MOT 输出 tracks CSV。",
            "如已批量转换，保存 tracks_geo.csv。",
            "现场靶标布置照片或截图。",
        ],
    )

    document.save(DOCX_PATH)
    print(DOCX_PATH)
    print(IMAGE_PATH)


if __name__ == "__main__":
    build_docx()
