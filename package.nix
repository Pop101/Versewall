{ lib, stdenvNoCC, python3, gtk3, gtk-layer-shell, gobject-introspection, wrapGAppsHook3 }:
stdenvNoCC.mkDerivation {
  pname = "versewall";
  version = "0.1.0";
  src = lib.cleanSource ./.;
  nativeBuildInputs = [ gobject-introspection wrapGAppsHook3 ];
  buildInputs = [
    (python3.withPackages (p: [ p.pygobject3 p.pycairo ]))
    gtk3 gtk-layer-shell
  ];
  dontBuild = true;
  installFlags = [ "PREFIX=$(out)" ];
  doCheck = true;
  checkPhase = ''
    python3 -m unittest discover -s tests -p 'test_*.py'
  '';
  meta = {
    description = "Time-synced lyrics on the Linux desktop wallpaper";
    mainProgram = "versewall";
    platforms = lib.platforms.linux;
  };
}
