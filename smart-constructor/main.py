import sys
from pdf_project.ui.app import PDFConstructorApp

if __name__ == "__main__":
    # Enable High-DPI support on Windows
    try:
        import ctypes
        if sys.platform.startswith("win"):
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass
    except Exception:
        pass

    # Launch the application
    app = PDFConstructorApp()
    app.mainloop()