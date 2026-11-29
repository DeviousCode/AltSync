# Installer artwork

Generated from the existing app icon and Horde header by
`python tools/prepare_installer_art.py`, also run by BUILD_WINDOWS.bat.
The generator requires Windows Segoe UI fonts and the companion's Pillow
dependency. There is no additional image generation or network call at build time.

- wizard-sidebar.png: branded Horde illustration for welcome and finish pages.
- wizard-background.png: quiet midnight-blue/purple clouds behind page controls.
- wizard-logo.png: app logo replacing the standard installer graphic.

The installer uses native Inno Setup dark Polar styling and title bar. The
underlying account, app setup, installation and uninstall behavior is unchanged.
