{ lib, python3Packages, gtk3, gtk-layer-shell, gobject-introspection, wrapGAppsHook3, inter }:
python3Packages.buildPythonApplication {
  pname = "versewall";
  version = "0.1.0";
  src = lib.cleanSource ./.;
  pyproject = true;
  build-system = [ python3Packages.setuptools ];
  dependencies = with python3Packages; [ pygobject3 pycairo ];
  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [ gtk3 gtk-layer-shell ];
  dontWrapGApps = true;
  preFixup = ''
    makeWrapperArgs+=("''${gappsWrapperArgs[@]}" --set VERSEWALL_FONT_FILE "${inter}/share/fonts/truetype/Inter.ttc")
  '';
  postInstall = ''
    install -Dm644 io.github.Pop101.Versewall.desktop "$out/share/applications/io.github.Pop101.Versewall.desktop"
  '';
  checkPhase = ''
    python -m unittest discover -s tests
  '';
  meta = {
    description = "Time-synced lyrics on the Linux desktop wallpaper";
    mainProgram = "versewall";
    platforms = lib.platforms.linux;
  };
}
