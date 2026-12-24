"""Launch PDFolio from source or a frozen desktop build."""

if __name__ == "__main__":
    from multiprocessing import freeze_support

    freeze_support()
    from pdfolio.desktop import main

    main()
