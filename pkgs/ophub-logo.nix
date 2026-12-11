# The logo (logo/*.svg) for what runs before or outside the palette:
#   share/icons/hicolor/*/apps/ophub.{svg,png}  the icon "ophub" (os-release LOGO)
#   share/icons/hicolor/*/apps/hub-<app>.{svg,png}  the apps' icons (logo/apps; the launcher's hub entries)
#   share/ophub/boot.png       the mark and name under the boot spinner (plymouth)
#   share/ophub/efi.png        the installer's UEFI boot screen (1920x1080)
#   share/ophub/bios.png       its legacy BIOS boot screen (800x600)
# The desktop draws it in the palette's colours instead (bin/theme: logo.svg, wall.png).
{
  runCommand,
  librsvg,
  makeFontsConf,
  inter,
}:

runCommand "ophub-logo"
  {
    nativeBuildInputs = [ librsvg ];
    FONTCONFIG_FILE = makeFontsConf { fontDirectories = [ inter ]; };
  }
  ''
    src=${../logo}
    icons=$out/share/icons/hicolor
    for svg in $src/ophub.svg $src/apps/*.svg; do
      name=$(basename $svg .svg)
      install -Dm644 $svg $icons/scalable/apps/$name.svg
      for s in 16 24 32 48 64 128 256 512; do
        mkdir -p $icons/''${s}x''${s}/apps
        rsvg-convert -w $s -h $s $svg -o $icons/''${s}x''${s}/apps/$name.png
      done
    done
    mkdir -p $out/share/pixmaps $out/share/ophub
    cp $icons/256x256/apps/ophub.png $out/share/pixmaps/ophub.png

    # the mark without its <svg> lines and comment, to place inside a larger picture
    mark=$(sed '1,3d;$d' $src/ophub.svg)
    # lockup W H X Y SIZE: the mark of SIZE at X,Y and "ophub NixOS" beside it
    lockup() {
      local w=$1 h=$2 x=$3 y=$4 s=$5
      cat <<EOF
    <svg xmlns="http://www.w3.org/2000/svg" width="$w" height="$h">
      <svg x="$x" y="$y" width="$s" height="$s" viewBox="0 0 64 64">$mark</svg>
      <text x="$((x + s * 5 / 4))" y="$((y + s * 3 / 4))" font-family="Inter" font-weight="600"
        font-size="$((s * 3 / 5))" letter-spacing="-1" fill="#e6e6e6">ophub
        <tspan font-weight="400" font-size="$((s / 4))" fill="#808080" dx="$((s / 8))">NixOS</tspan></text>
    </svg>
    EOF
    }
    # plymouth's bgrt theme puts this at the bottom of a black screen
    lockup 300 80 8 8 64 >boot.svg
    rsvg-convert boot.svg -o $out/share/ophub/boot.png
    # the boot menus write their entries at the top left: the name sits bottom right
    lockup 1920 1080 1400 880 112 >efi.svg
    rsvg-convert -b black efi.svg -o $out/share/ophub/efi.png
    lockup 800 600 480 500 56 >bios.svg
    rsvg-convert -b black bios.svg -o $out/share/ophub/bios.png
  ''
