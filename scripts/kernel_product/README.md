# Kernel Core desktop builds

Build on the target operating system; PyInstaller does not create Windows binaries from Linux or Linux binaries from Windows.

Linux:

    bash scripts/kernel_product/build_desktop.sh

Windows PowerShell:

    .\scripts\kernel_product\build_desktop.ps1

The executable is written to dist/. Run the build locally on each supported OS. No CI workflow is used. Tk support must be present in the Python installation used for the build.
