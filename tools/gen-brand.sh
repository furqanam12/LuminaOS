#!/bin/bash
# Generates GRUB theme, Plymouth theme and Calamares artwork for LuminaOS.
# The "First Light / Aurora" artwork shared by Plymouth and GRUB is rendered
# by tools/brand-render.py (Pillow + Inter), so the same code can run on the
# Windows dev machine for previews.
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"; B="$HERE/build/brand"; UI="$HERE/src/ui"
mkdir -p "$B/grub/lumina" "$B/plymouth/lumina" "$B/calamares"
rsvg-convert -w 512 -h 512 "$UI/img/apps/logo.svg" -o "$B/logo-512.png"
rsvg-convert -w 256 -h 256 "$UI/img/apps/logo.svg" -o "$B/logo-256.png"
rsvg-convert -w 128 -h 128 "$UI/img/apps/logo.svg" -o "$B/logo-128.png"
rsvg-convert -w 96 -h 96 "$UI/img/apps/logo.svg" -o "$B/logo-96.png"
INTER=/usr/share/fonts/opentype/inter

# GRUB: aurora background with the hero lockup, glass menu and rose pill.
python3 "$HERE/tools/brand-render.py" --logo "$B/logo-512.png" --inter "$INTER" --out "$B" --only grub
grub-mkfont -s 22 -o "$B/grub/lumina/inter-22.pf2" "$INTER/Inter-Regular.otf"
grub-mkfont -s 16 -o "$B/grub/lumina/inter-16.pf2" "$INTER/Inter-Regular.otf"
cat > "$B/grub/lumina/theme.txt" <<'T'
title-text: ""
desktop-image: "background.png"
desktop-color: "#07070d"
terminal-font: "Inter Regular 16"
terminal-box: "menu_*.png"
+ boot_menu {
  left = 50%-300
  top = 50%+20
  width = 600
  height = 210
  item_font = "Inter Regular 22"
  item_color = "#e9e9f2"
  selected_item_color = "#ffffff"
  item_height = 40
  item_padding = 14
  item_spacing = 16
  icon_width = 0
  icon_height = 0
  menu_pixmap_style = "menu_*.png"
  selected_item_pixmap_style = "select_*.png"
  scrollbar = false
}
+ label {
  left = 0
  top = 100%-56
  width = 100%
  align = "center"
  id = "__timeout__"
  text = "Starting LuminaOS in %d seconds  ·  ↑ ↓ to choose, Enter to boot"
  font = "Inter Regular 16"
  color = "#ffffff90"
}
T

# Plymouth: baked aurora screen + logo/glow/comet sprites (script theme).
python3 "$HERE/tools/brand-render.py" --logo "$B/logo-512.png" --inter "$INTER" --out "$B" --only plymouth
cat > "$B/plymouth/lumina/lumina.plymouth" <<'T'
[Plymouth Theme]
Name=LuminaOS
Description=LuminaOS boot splash
ModuleName=script

[script]
ImageDir=/usr/share/plymouth/themes/lumina
ScriptFile=/usr/share/plymouth/themes/lumina/lumina.script
T
cat > "$B/plymouth/lumina/lumina.script" <<'T'
# LuminaOS "First Light / Aurora" boot splash.
# The midnight sky, wordmark, tagline, track and footer are baked into
# bg.png at 1920x1080.  The mark, its pulsing halo and the comet are sprites
# placed from the real screen height, so 1280x800, 1080p and 4K all line up.
Window.SetBackgroundTopColor(0.027, 0.027, 0.051);
Window.SetBackgroundBottomColor(0.027, 0.027, 0.047);

W = Window.GetWidth();
H = Window.GetHeight();
s = H / 1080.0;
cx = W / 2;
cy = H * 0.42;
mk = H * 0.16;

bg.sprite = Sprite(Image("bg.png").Scale(W, H));
bg.sprite.SetPosition(0, 0, -1000);

glow.sprite = Sprite(Image("glow.png").Scale(Math.Int(mk * 3), Math.Int(mk * 3)));
glow.sprite.SetPosition(cx - mk * 1.5, cy - mk * 1.5, 1);

logo.sprite = Sprite(Image("logo.png").Scale(Math.Int(mk), Math.Int(mk)));
logo.sprite.SetPosition(cx - mk / 2, cy - mk / 2, 2);

cw = Math.Int(192 * s);
ch = Math.Int(16 * s);
comet_img = Image("comet.png").Scale(cw, ch);
comet.sprite = Sprite(comet_img);
tw = W * 380 / 1920;
track_x = cx - tw / 2;
track_y = H * 0.695;
comet.sprite.SetPosition(track_x - cw, track_y - ch / 2, 2);

t = 0;
fun refresh() {
  t = t + 1;
  glow.sprite.SetOpacity(0.56 + 0.22 * Math.Sin(t * 0.05));
  logo.sprite.SetOpacity(0.97 + 0.03 * Math.Sin(t * 0.05));
  p = (t % 95) / 95;
  e = p * p * (3 - 2 * p);
  comet.sprite.SetPosition(track_x - cw + e * (tw + cw), track_y - ch / 2, 2);
  comet.sprite.SetOpacity(0.96);
}
Plymouth.SetRefreshFunction(refresh);

msg.sprite = Sprite();
fun message_cb(text) {
  msg.image = Image.Text(text, 1, 1, 1, 0.55, "Inter 14");
  msg.sprite.SetImage(msg.image);
  msg.sprite.SetPosition(cx - msg.image.GetWidth() / 2, H * 0.735, 3);
}
Plymouth.SetMessageFunction(message_cb);
fun password_cb(prompt, bullets) { message_cb(prompt + "  " + bullets); }
Plymouth.SetDisplayPasswordFunction(password_cb);
T

# Calamares artwork
convert "$UI/img/wallpapers/aurora.jpg" -resize 800x440^ -gravity center -extent 800x440 -fill '#0b0b12' -colorize 45% \
  "$B/logo-96.png" -gravity center -geometry +0-70 -composite \
  -font "$INTER/Inter-Bold.otf" -pointsize 40 -fill white -annotate +0+30 'Welcome to LuminaOS' \
  -font "$INTER/Inter-Regular.otf" -pointsize 17 -fill '#ffffffc0' -annotate +0+78 'Install it to keep your apps, files and settings.' "$B/calamares/welcome.png"
for i in 1 2 3; do
  case $i in 1) T1='A desktop that feels familiar'; T2='Start menu, taskbar-style dock and snap layouts like Windows 11.';;
             2) T1='Smooth, fluid motion'; T2='macOS-style dock, Launchpad and spring animations.';;
             3) T1='Thousands of free apps'; T2='Get apps from the Lumina Store, and run many Windows programs with Wine.';; esac
  convert "$UI/img/wallpapers/aurora.jpg" -resize 800x440^ -gravity center -extent 800x440 -fill '#0b0b12' -colorize 60% \
    -font "$INTER/Inter-Bold.otf" -pointsize 34 -fill white -gravity center -annotate +0-20 "$T1" \
    -font "$INTER/Inter-Regular.otf" -pointsize 17 -fill '#ffffffc0' -annotate +0+30 "$T2" "$B/calamares/slide$i.png"
done
cp "$B/logo-256.png" "$B/calamares/logo.png"
echo "brand assets in $B"
