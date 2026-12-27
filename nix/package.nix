{ lib, python3Packages }:

python3Packages.buildPythonApplication {
  pname = "ut161e-scpi";
  version = "0.1.0";
  pyproject = true;

  src = lib.fileset.toSource {
    root = ../.;
    fileset = lib.fileset.unions [
      ../pyproject.toml
      ../README.md
      ../LICENSE
      ../src
      ../tests
      ../udev
    ];
  };

  build-system = [ python3Packages.setuptools ];

  nativeCheckInputs = [ python3Packages.unittestCheckHook ];
  unittestFlags = [
    "-s"
    "tests"
  ];

  # For services.udev.packages
  postInstall = ''
    install -Dm444 udev/70-ut161e.rules $out/lib/udev/rules.d/70-ut161e.rules
  '';

  meta = {
    description = "SCPI server and logger for the UNI-T UT161E multimeter";
    license = lib.licenses.gpl3Plus;
    mainProgram = "ut161e-scpi";
    platforms = lib.platforms.linux;
  };
}
