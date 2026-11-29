# Header artwork

The companion loads `header-horde.png` directly. Replace this file to change the
banner, then rebuild the executable. The build scripts bundle only this active
header image. The app crops it to fill the whole title bar, including the button
area, with the flag left of the controls and clouds behind them. It applies a dark
gradient behind the logo and text. The light theme keeps its plain header.

The replacement is AI-generated Horde-themed fantasy artwork requested by the
owner, using the former header as a composition and palette reference. The
original embedded image is preserved only in the owner's local rollback archive;
it is not bundled into the executable. The application logo and tray
icon still come from `../../altsync.ico`.
