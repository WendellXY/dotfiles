{ pkgs, ... }:
{
  environment.systemPackages = with pkgs; [
    ffmpeg
    ffmpegthumbnailer
    imagemagick
  ];
}
