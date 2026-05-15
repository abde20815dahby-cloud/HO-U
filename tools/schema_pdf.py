"""Standalone « Schéma du réseau » PDF (A4) with optional white-margin trim for raster uploads."""

import logging
import os
import shutil
import tempfile

import fitz  # PyMuPDF
from fpdf import FPDF
from PIL import Image, ImageOps

from .utils import safe_txt


def process_gnss_schema_vip(input_pdf_path, output_pdf_path):
    """
    Même logique que le script autonome ``schema_gnss_merchich_vip_fix`` (sans Tk) :
    lit ``input_pdf_path``, compose la page VIP, enregistre ``output_pdf_path``.
    """
    src_doc = None
    out_doc = None
    try:
        src_doc = fitz.open(input_pdf_path)
        out_doc = fitz.open()

        # ورقة A4 بالعرض
        out_page = out_doc.new_page(width=842, height=595)
        w, h = out_page.rect.width, out_page.rect.height

        # ==========================================
        # 1. الإطار الخارجي والداخلي
        # ==========================================
        margin = 20
        out_page.draw_rect(fitz.Rect(margin, margin, w - margin, h - margin), color=(0, 0, 0), width=2)
        inner_m = margin + 4
        out_page.draw_rect(fitz.Rect(inner_m, inner_m, w - inner_m, h - inner_m), color=(0.2, 0.2, 0.2), width=0.5)

        # ==========================================
        # 2. الكارتوش (Cartouche)
        # ==========================================
        cart_h = 70
        cart_y = h - inner_m - cart_h

        cart_rect = fitz.Rect(inner_m, cart_y, w - inner_m, h - inner_m)
        out_page.draw_rect(cart_rect, color=(0, 0, 0), fill=(0.96, 0.96, 0.96), width=1)

        col1 = inner_m + 150
        col2 = col1 + 250
        col3 = col2 + 220

        out_page.draw_line(fitz.Point(col1, cart_y), fitz.Point(col1, h - inner_m), color=(0.5, 0.5, 0.5), width=0.5)
        out_page.draw_line(fitz.Point(col2, cart_y), fitz.Point(col2, h - inner_m), color=(0.5, 0.5, 0.5), width=0.5)
        out_page.draw_line(fitz.Point(col3, cart_y), fitz.Point(col3, h - inner_m), color=(0.5, 0.5, 0.5), width=0.5)

        # --- الخانة 1: المملكة المغربية ---
        out_page.insert_textbox(
            fitz.Rect(inner_m, cart_y + 18, col1, h - inner_m),
            "ROYAUME DU MAROC\n\nA. N. C. F. C. C",
            fontname="tibo",
            fontsize=11,
            align=1,
            color=(0.1, 0.1, 0.1),
        )

        # --- الخانة 2: العنوان ---
        out_page.insert_textbox(
            fitz.Rect(col1, cart_y + 25, col2, h - inner_m),
            "SCHÉMA DU RÉSEAU GNSS",
            fontname="tibo",
            fontsize=15,
            align=1,
            color=(0, 0, 0),
        )

        # --- الخانة 3: النظام الإحداثي ---
        out_page.insert_text(
            fitz.Point(col2 + 35, cart_y + 20),
            "SYSTÈME DE COORDONNÉES",
            fontname="tibo",
            fontsize=11,
            color=(0.1, 0.1, 0.1),
        )

        out_page.draw_line(
            fitz.Point(col2 + 40, cart_y + 28), fitz.Point(col3 - 40, cart_y + 28), color=(0.3, 0.3, 0.3), width=0.5
        )

        out_page.insert_text(
            fitz.Point(col2 + 25, cart_y + 45),
            "Géodésie       :",
            fontname="tiro",
            fontsize=10,
            color=(0.4, 0.4, 0.4),
        )
        out_page.insert_text(
            fitz.Point(col2 + 95, cart_y + 45),
            "Merchich",
            fontname="tibo",
            fontsize=10,
            color=(0, 0, 0),
        )

        out_page.insert_text(
            fitz.Point(col2 + 25, cart_y + 60),
            "Projection     :",
            fontname="tiro",
            fontsize=10,
            color=(0.4, 0.4, 0.4),
        )
        out_page.insert_text(
            fitz.Point(col2 + 95, cart_y + 60),
            "Nord Maroc (Zone 1)",
            fontname="tibo",
            fontsize=10,
            color=(0, 0, 0),
        )

        # --- الخانة 4: الكاشي والتوقيع ---
        out_page.insert_textbox(
            fitz.Rect(col3, cart_y + 15, w - inner_m, h - inner_m),
            "L'Ingénieur Géomètre Topographe\n(Signature et Cachet)",
            fontname="tiro",
            fontsize=9,
            align=1,
            color=(0.2, 0.2, 0.2),
        )

        # ==========================================
        # 3. عيون الذكاء الاصطناعي (تحديد الشيمة دقيق)
        # ==========================================
        src_page = src_doc[0]
        s_rect = src_page.rect
        elements_rects = []

        m_x = s_rect.width * 0.05
        m_y = s_rect.height * 0.05
        zone_utile = fitz.Rect(s_rect.x0 + m_x, s_rect.y0 + m_y, s_rect.x1 - m_x, s_rect.y1 - m_y)

        for d in src_page.get_drawings():
            r = d["rect"]
            if not r.intersects(zone_utile):
                continue
            elements_rects.append(r)

        for b in src_page.get_text("blocks"):
            r = fitz.Rect(b[:4])
            if r.intersects(zone_utile):
                elements_rects.append(r)

        if elements_rects:
            clip_box = elements_rects[0]
            for r in elements_rects[1:]:
                clip_box = clip_box | r

            # حيدنا المساحة الزايدة باش يجي العبار لاصق ويتمدد
            clip_box = clip_box & s_rect
        else:
            clip_box = s_rect + fitz.Rect(60, 60, -60, -60)

        # ==========================================
        # 4. إدخال الشيمة (مجبودة حتى للكادر)
        # ==========================================
        # حيدنا ديك الـ (+5) باش تلصق مع إطار الكادر والكارتوش
        schema_rect = fitz.Rect(inner_m, inner_m, w - inner_m, cart_y)

        # keep_proportion=False باش تجبد وتعمر المساحة كاملة
        out_page.show_pdf_page(schema_rect, src_doc, 0, clip=clip_box, keep_proportion=False)

        # حفظ الملف
        out_doc.save(output_pdf_path)
        return output_pdf_path
    except Exception as e:
        logging.error("process_gnss_schema_vip: %s", e, exc_info=True)
        raise
    finally:
        if out_doc is not None:
            try:
                out_doc.close()
            except Exception:
                pass
        if src_doc is not None:
            try:
                src_doc.close()
            except Exception:
                pass


def trim_white_margins(img_path, output_temp_path):
    """
    Crop uniform white margins around a CAD-style raster export.
    Returns ``output_temp_path`` on success, else ``img_path``.
    """
    try:
        image = Image.open(img_path).convert("RGB")
        invert_im = ImageOps.invert(image)
        image_box = invert_im.getbbox()
        if image_box:
            cropped = image.crop(image_box)
            cropped.save(output_temp_path)
            return output_temp_path
    except Exception as e:
        logging.error("trim_white_margins: %s", e, exc_info=True)
    return img_path


class _SchemaReseauPDF(FPDF):
    """Single-page layout: no running header/footer (title drawn in body)."""

    def __init__(self):
        super().__init__(orientation="P", unit="mm", format="A4")

    def header(self):
        pass

    def footer(self):
        self.set_y(-12)
        self.set_font("times", "", 9)
        self.set_text_color(100, 100, 100)
        self.cell(0, 8, safe_txt(f"Page {self.page_no()}"), align="R")


def _layout_image_mm(pil_path, max_w_mm, max_h_mm):
    """Return (w_mm, h_mm) to fit inside a box preserving aspect ratio."""
    with Image.open(pil_path) as im:
        pw, ph = im.size
    if pw <= 0 or ph <= 0:
        return max_w_mm, max_h_mm
    aspect = ph / float(pw)
    w_mm = max_w_mm
    h_mm = w_mm * aspect
    if h_mm > max_h_mm:
        h_mm = max_h_mm
        w_mm = h_mm / aspect if aspect else max_w_mm
    return float(w_mm), float(h_mm)


def build_standalone_schema_pdf(source_path, output_path):
    """
    Write ``Schéma_du_réseau.pdf`` to ``output_path``.

    - Raster (png/jpg/jpeg): auto white-trim, A4 page with title and CAD-style frame.
    - PDF: copied to ``output_path`` (no merge with other reports).
    """
    if not source_path or not os.path.isfile(source_path):
        return False

    low = source_path.lower()
    if low.endswith(".pdf"):
        try:
            shutil.copy2(source_path, output_path)
            return True
        except OSError as e:
            logging.error("Schéma PDF (copie): %s", e, exc_info=True)
            return False

    if not low.endswith((".png", ".jpg", ".jpeg")):
        logging.warning("Schéma: format non pris en charge (%s)", source_path)
        return False

    trimmed_path = source_path
    tmp_trim = None
    try:
        fd, tmp_trim = tempfile.mkstemp(suffix="_schema_trim.png")
        os.close(fd)
        trimmed_try = trim_white_margins(source_path, tmp_trim)
        if (
            trimmed_try == tmp_trim
            and os.path.isfile(tmp_trim)
            and os.path.getsize(tmp_trim) > 0
        ):
            trimmed_path = tmp_trim
        else:
            try:
                if tmp_trim and os.path.isfile(tmp_trim):
                    os.remove(tmp_trim)
            except OSError:
                pass
            tmp_trim = None

        pdf = _SchemaReseauPDF()
        pdf.set_margins(12, 12, 12)
        pdf.set_auto_page_break(False)
        pdf.add_page()

        pdf.set_draw_color(30, 30, 30)
        pdf.set_text_color(25, 25, 25)

        # Accent rule under title block
        pdf.set_line_width(0.6)
        pdf.line(18, 26, 210 - 18, 26)

        pdf.set_font("times", "B", 22)
        pdf.set_xy(12, 14)
        pdf.cell(186, 11, safe_txt("SCHÉMA DU RÉSEAU"), align="C")

        pdf.set_font("times", "I", 11)
        pdf.set_text_color(70, 70, 70)
        pdf.set_xy(12, 27)
        pdf.cell(186, 6, safe_txt("Plan de réseau — document autonome"), align="C")
        pdf.set_text_color(0, 0, 0)

        content_top = 38.0
        max_w, max_h = 186.0, 247.0
        w_mm, h_mm = _layout_image_mm(trimmed_path, max_w, max_h)
        x_img = 12.0 + (186.0 - w_mm) / 2.0

        pad = 1.2
        ox, oy = x_img - pad, content_top - pad
        ow, oh = w_mm + 2 * pad, h_mm + 2 * pad

        try:
            pdf.image(trimmed_path, x=x_img, y=content_top, w=w_mm, h=h_mm)
        except Exception as e:
            logging.error("Schéma image FPDF: %s", e, exc_info=True)
            pdf.set_font("times", "I", 12)
            pdf.set_xy(12, content_top + 20)
            pdf.multi_cell(186, 8, safe_txt(f"(Impossible d'afficher l'image : {e})"), align="C")
            pdf.output(output_path)
            return os.path.isfile(output_path)

        # CAD-style double frame on top of the raster
        pdf.set_draw_color(0, 0, 0)
        pdf.set_line_width(0.55)
        pdf.rect(ox, oy, ow, oh, style="D")

        pdf.set_draw_color(60, 60, 60)
        pdf.set_line_width(0.2)
        pdf.rect(ox + 1.0, oy + 1.0, ow - 2.0, oh - 2.0, style="D")

        pdf.output(output_path)
        return os.path.isfile(output_path)
    finally:
        if tmp_trim and os.path.isfile(tmp_trim):
            try:
                os.remove(tmp_trim)
            except OSError:
                pass
