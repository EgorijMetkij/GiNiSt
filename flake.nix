{
  description = "GiNiSt — Git + Nix + Strata Multi-Platform AI Orchestrator";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      systemSpec = import ./system.nix;
    in {
      inherit systemSpec;
      ginistConfig = systemSpec.platforms;
    };
}
