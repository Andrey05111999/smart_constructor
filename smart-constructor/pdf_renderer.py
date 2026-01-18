import os
import sys
import tempfile
import io
import subprocess
from tkinter import messagebox

from .config import APP_DIR, ROWS, ITEMS_DEFAULT, MODES, RU_MONTHS
from .utils import parse_int_relaxed, parse_float_relaxed, numbers_only, he_month

class PDFRenderer:
    def __init__(self, app):
        # app reference allows accessing parent window for errors
        self.app = app

    def _rtl(self, s: str) -> str:
        try:
            from bidi.algorithm import get_display
            return get_display(str(s))
        except Exception:
            return str(s)

    def _find_he_font(self) -> tuple[bool, str, str | None]:
        try_paths = [
            os.path.join(APP_DIR, "fonts", "DejaVuSans.ttf"),
            os.path.join(APP_DIR, "DejaVuSans.ttf"),
        ]
        if sys.platform.startswith("win"):
            try_paths += [r"C:\Windows\Fonts\Arial.ttf", r"C:\Windows\Fonts\ARIAL.TTF"]
        elif sys.platform == "darwin":
            try_paths += ["/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"]
        else:
            try_paths += [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
            ]

        for p in try_paths:
            if os.path.exists(p):
                fname = os.path.splitext(os.path.basename(p))[0]
                return True, fname, p

        return False, "Helvetica", None

    def _collect_totals(self, state: dict, codes: list[str]) -> tuple[dict, float, float, float, float, float]:
        totals: dict[str, dict] = {}
        rows = state.get("rows") or []
        prices = state.get("prices") or {}
        for c in codes:
            qty = 0
            for r in rows[:ROWS]:
                it = (r.get("items") or {}).get(c, {})
                qty += parse_int_relaxed(it.get("buy")) - parse_int_relaxed(it.get("ret"))
            price = parse_float_relaxed(prices.get(c, "0"))
            totals[c] = {"qty": qty, "price": price, "value": qty * price}
        subtotal = sum(t["value"] for t in totals.values())
        disc_pct = max(0.0, min(100.0, parse_float_relaxed(state.get("discount"))))
        after_disc = subtotal * (1 - disc_pct / 100.0)
        vat_pct  = max(0.0, min(100.0, parse_float_relaxed(state.get("vat"))))

        total = after_disc * (1 + vat_pct / 100.0)
        return totals, subtotal, disc_pct, after_disc, vat_pct, total

    def build_pdf(self, state: dict, output_path: str | None = None, open_after: bool = True) -> str | None:
        # deps
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            from reportlab.lib.styles import ParagraphStyle
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
            from reportlab.lib import colors
        except Exception:
            messagebox.showerror("ReportLab", "Установите зависимости:\n  pip install reportlab python-bidi")
            return None

        heb_ok, font_name, font_path = self._find_he_font()
        if heb_ok and font_path:
            try:
                pdfmetrics.registerFont(TTFont(font_name, font_path))
            except Exception as e:
                heb_ok, font_name = False, "Helvetica"
                messagebox.showwarning(
                    "PDF",
                    f"Ошибка регистрации шрифта ({e}). Используем системный шрифт и подписи без иврита."
                )

        if not heb_ok:
            font_name = "Helvetica"
            messagebox.showwarning(
                "PDF",
                "Шрифт с поддержкой иврита не найден. PDF будет построен с русскими/латинскими подписями."
            )

        def H(s_he: str, s_fallback: str) -> str:
            return self._rtl(s_he) if heb_ok else s_fallback

        def H_MONTH(mm: str) -> str:
            if heb_ok:
                return self._rtl(he_month(mm))  # he_month already clamps 1..12
            try:
                idx = max(1, min(12, int(mm))) - 1
            except Exception:
                idx = 0
            return RU_MONTHS[idx]

        # read state
        store = (state.get("store") or "").strip()
        mm = (str(state.get("month") or "")).zfill(2)
        listn = (state.get("listnum") or "").strip()

        mode = (state.get("mode") or "default").strip().lower()
        edits = state.get("code_edits") or []
        saved_codes: list[str] = state.get("codes") or []
        codes = (
            saved_codes if saved_codes
            else ([str(v).strip() for v in edits if str(v).strip()] if mode in ("other", "empty") else MODES.get(mode, ITEMS_DEFAULT))
        )[:4]
        if not codes:
            codes = ITEMS_DEFAULT[:]

        # keep only rows with any content
        rows = []
        for r in (state.get("rows") or [])[:ROWS]:
            date, num = (r.get("date") or "").strip(), (r.get("num") or "").strip()
            items = r.get("items") or {}
            has = bool(date or num or any(items.get(c, {}).get("buy") or items.get(c, {}).get("ret") for c in codes))
            if has:
                rows.append(r)

        # totals
        totals, subtotal, disc_pct, after_disc, vat_pct, total = self._collect_totals(state, codes)
        disc_amt = subtotal * (disc_pct / 100.0)
        vat_amt = after_disc * (vat_pct / 100.0)

        # layout metrics (must match SimpleDocTemplate margins)
        page_w, _page_h = A4
        margin = 36
        content_w = page_w - 2 * margin

        # styles
        p_he = ParagraphStyle("he", fontName=font_name, fontSize=11, leading=14, alignment=2)
        p_sm = ParagraphStyle("he_sm", fontName=font_name, fontSize=10, leading=13, alignment=2)

        def header_par() -> Paragraph:
            parts = []
            if store and mode != "empty":
                parts.append(self._rtl(store) if heb_ok else store)
            parts += [H_MONTH(mm), self._rtl(listn) if heb_ok else listn]
            return Paragraph("     |     ".join([p for p in parts if p]), p_he)

        def mk_table(slice_rows):
            head1 = [H("תאריך", "Дата"), H("מספר", "Номер")]
            head2 = ["", ""]
            for c in codes:
                head1 += [H(f"קוד {c}", f"Код {c}"), ""]
                head2 += [H("קנייה", "П-ка"), H("החזרה", "В-ат")]
            data = [head1, head2]
            for r in slice_rows:
                row = [self._rtl(r.get("date", "")) if heb_ok else r.get("date", ""),
                       self._rtl(r.get("num", "")) if heb_ok else r.get("num", "")]
                for c in codes:
                    it = r.get("items", {}).get(c, {})
                    row += [numbers_only(it.get("buy", "")), numbers_only(it.get("ret", ""))]
                data.append(row)

            n_sub = 2 * len(codes)
            date_w, num_w = 70, 55
            rest_w = max(40, (content_w - date_w - num_w) / max(1, n_sub))
            colw = [date_w, num_w] + [rest_w] * n_sub

            tbl = Table(data, colWidths=colw, hAlign="RIGHT", repeatRows=2)
            spans = [("SPAN", (0, 0), (0, 1)), ("SPAN", (1, 0), (1, 1))]
            for i in range(len(codes)):
                base = 2 + i * 2
                spans.append(("SPAN", (base, 0), (base + 1, 0)))
            style = TableStyle([
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 1), colors.HexColor("#F2F2F2")),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
            ] + spans)
            tbl.setStyle(style)
            return tbl

        # page slices: if >30 dated rows → 2 pages
        date_rows = [r for r in rows if (r.get("date") or "").strip()]
        if len(date_rows) > 30:
            first, rest, cnt = [], [], 0
            for r in rows:
                if (r.get("date") or "").strip():
                    cnt += 1
                (first if cnt <= 30 else rest).append(r)
            slices = [first, rest]
        else:
            slices = [rows]

        # choose output
        if not output_path:
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf", prefix="preview_")
            tmp.close()
            output_path = tmp.name

        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            rightMargin=margin,
            leftMargin=margin,
            topMargin=margin,
            bottomMargin=margin,
            title=H("דוח סיכום", "Сводный отчёт"),
        )

        story = []
        for i, part in enumerate(slices):
            if i > 0:
                story.append(PageBreak())
            story += [header_par(), Spacer(1, 10), mk_table(part)]
            if i == len(slices) - 1:
                story.append(Spacer(1, 10))
                # per-code lines
                for c, t in totals.items():
                    line = f"{H('סה״כ קוד', 'Итого по коду')} {self._rtl(c) if heb_ok else c}: " \
                           f"{H('כמות', 'Кол-во')} {t['qty']} × {H('מחיר', 'Цена')} {t['price']:.2f} = {t['value']:.2f}"
                    story.append(Paragraph(line, p_sm))
                # totals block
                story += [
                    Spacer(1, 6),
                    Paragraph(f"{H('סה״כ לפני הנחה', 'Сумма до скидки')}: {subtotal:.2f}", p_he),
                    Paragraph(f"{H('סכום ההנחה', 'Скидка')} ({disc_pct:.1f}%): -{disc_amt:.2f}", p_he),
                    Paragraph(f"{H('מחיר לאחר הנחה', 'После скидки')}: {after_disc:.2f}", p_he),
                    Paragraph(f"{H('מע״מ בלבד', 'НДС (сумма)')} ({vat_pct:.1f}%): {vat_amt:.2f}", p_he),
                    Paragraph(f"{H('מחיר סופי כולל מע״מ', 'Итого с НДС')} ({vat_pct:.1f}%): {total:.2f}", p_he),
                ]

        try:
            doc.build(story)
        except Exception as e:
            messagebox.showerror("PDF", f"Не удалось построить PDF:\n{e}")
            return None

        try:
            with open(output_path, "wb") as f:
                f.write(buf.getvalue())
        except Exception as e:
            messagebox.showerror("PDF", f"Не удалось записать PDF:\n{e}")
            return None

        if open_after:
            self._open_external(output_path)
        return output_path

    @staticmethod
    def _open_external(path: str):
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)  # type: ignore
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as e:
            messagebox.showinfo("PDF", f"PDF создан:\n{path}\nОткройте вручную.\n{e}")