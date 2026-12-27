{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.services.ut161e-scpi;
in
{
  options.services.ut161e-scpi = {
    enable = lib.mkEnableOption "the SCPI bridge for the UNI-T UT161E multimeter";

    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ./package.nix { };
      defaultText = lib.literalExpression "pkgs.callPackage ./package.nix { }";
      description = "Package providing ut161e-scpi, scpi-log, scpi-ctl and the udev rule.";
    };

    host = lib.mkOption {
      type = lib.types.str;
      default = "127.0.0.1";
      description = "Address to listen on. There is no authentication.";
    };

    port = lib.mkOption {
      type = lib.types.port;
      default = 5025;
      description = "TCP port of the SCPI server. The firewall is not opened.";
    };
  };

  config = lib.mkIf cfg.enable {
    environment.systemPackages = [ cfg.package ];
    services.udev.packages = [ cfg.package ];

    # Started by the udev rule, exits when the cable is unplugged
    systemd.user.services.ut161e-scpi = {
      description = "SCPI bridge for the UT161E multimeter";
      serviceConfig.ExecStart = "${lib.getExe cfg.package} --host ${cfg.host} --port ${toString cfg.port}";
    };
  };
}
