{
  description = "DotMatrix — a programming font inspired by the Epson FX-80 dot matrix printer";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs =
    { self, nixpkgs }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
        "x86_64-darwin"
        "aarch64-darwin"
      ];
      forAllSystems = nixpkgs.lib.genAttrs systems;

      version = "2.000";

      formats = {
        otf = {
          dir = "otf";
          ext = "otf";
          dest = "share/fonts/opentype";
        };
        ttf = {
          dir = "ttf";
          ext = "ttf";
          dest = "share/fonts/truetype";
        };
        webfonts = {
          dir = "webfonts";
          ext = "woff2";
          dest = "share/fonts/woff2";
        };
      };

      mkPackages =
        pkgs:
        let
          inherit (pkgs) lib stdenvNoCC;

          mkFont = lib.makeOverridable (
            {
              pname ? "dotmatrix",
              format ? "otf",
              families ? [
                "Code"
                "Mono"
                "Sans"
              ],
            }:
            let
              fmt = formats.${format};
              srcDir = ./fonts + "/${fmt.dir}";
            in
            stdenvNoCC.mkDerivation {
              inherit pname version;

              src = lib.fileset.toSource {
                root = ./.;
                fileset = lib.fileset.unions [
                  ./OFL.txt
                  (lib.fileset.fileFilter (
                    file:
                    file.hasExt fmt.ext
                    && builtins.any (family: lib.hasPrefix "DotMatrix${family}" file.name) families
                  ) srcDir)
                ];
              };

              dontConfigure = true;
              dontBuild = true;

              installPhase = ''
                runHook preInstall

                install -Dm644 fonts/${fmt.dir}/*.${fmt.ext} -t "$out/${fmt.dest}"
                install -Dm644 OFL.txt -t "$out/share/licenses/${pname}"

                runHook postInstall
              '';

              meta = {
                description = "Dot matrix programming font inspired by the Epson FX-80";
                homepage = "https://github.com/Gissio/font_DotMatrix";
                license = lib.licenses.ofl;
                platforms = lib.platforms.all;
              };
            }
          );

          dotmatrix = mkFont { };
        in
        {
          default = dotmatrix;
          inherit dotmatrix;
          dotmatrix-otf = dotmatrix;
          dotmatrix-ttf = mkFont {
            pname = "dotmatrix-ttf";
            format = "ttf";
          };
          dotmatrix-webfonts = mkFont {
            pname = "dotmatrix-webfonts";
            format = "webfonts";
          };
          dotmatrix-code = mkFont {
            pname = "dotmatrix-code";
            families = [ "Code" ];
          };
          dotmatrix-mono = mkFont {
            pname = "dotmatrix-mono";
            families = [ "Mono" ];
          };
          dotmatrix-sans = mkFont {
            pname = "dotmatrix-sans";
            families = [ "Sans" ];
          };
        };
    in
    {
      packages = forAllSystems (system: mkPackages nixpkgs.legacyPackages.${system});

      overlays = {
        default = final: _prev: builtins.removeAttrs (mkPackages final) [ "default" ];
        dotmatrix = self.overlays.default;
      };

      nixosModules = {
        default =
          { pkgs, ... }:
          {
            fonts.packages = [ (mkPackages pkgs).dotmatrix ];
          };
        dotmatrix = self.nixosModules.default;
      };
    };
}
