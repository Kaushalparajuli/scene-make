{ pkgs, ... }:

{
  # Add the texlive-small package to your environment
  packages = [
    pkgs.texlive.combined.scheme-small
  ];
}
