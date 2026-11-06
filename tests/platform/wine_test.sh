#!/bin/bash
# Runs INSIDE a debian:13 amd64 container with wine: wine_test.sh
# /w holds Sparky/ (the installed tree from build/windows/nsis), mock_ai_server.py and web/.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive WINEDEBUG=-all QT_QPA_PLATFORM=offscreen
# NSIS emits a 32-bit launcher even though the installed app is 64-bit.
dpkg --add-architecture i386
apt-get update -qq >/dev/null
apt-get install -y -qq wine wine64 wine32:i386 python3 xvfb xauth >/dev/null 2>&1
# Wine 10's builtin UCRT lacks crealf used by NumPy. Use the Microsoft
# UCRT that pynsist already includes in this installer (normal Windows has it).
export WINEPATH='C:\windows\system32;C:\windows'
wineboot -u >/dev/null 2>&1
cp /w/msvcrt/ucrtbase.dll "${WINEPREFIX:-$HOME/.wine}/drive_c/windows/system32/ucrtbase.dll"
export WINEDLLOVERRIDES="ucrtbase=n,b"
PY="wine /w/Sparky/Python/python.exe"
APP="/w/Sparky/Sparky.launch.pyw"
python3 /w/mock_ai_server.py 8773 >/dev/null 2>&1 &
(cd /w/web && python3 -m http.server 8899 >/dev/null 2>&1 &)
sleep 1
echo "--- selfcheck"
SPARKY_SELFCHECK_AI_URL=http://127.0.0.1:8773 $PY $APP selfcheck 2>&1 | grep "Sparky" | tail -1
echo "--- run a program"
printf 'say 6 * 7\n' > /tmp/t.spark && $PY $APP run 'Z:\tmp\t.spark' 2>&1 | tail -1
echo "--- the IDE"
$PY $APP selfcheck ui 'Z:\w\shot-windows.png' 2>&1 | grep "lines drawn"
echo "--- the 4.0 Maker"
$PY $APP selfcheck maker 'Z:\w\shot-maker-windows.png' 2>&1 | tee /w/maker-windows.raw.log | grep "^Maker .*CAD: OpenCascade | physics: MuJoCo .*hardware step: ok.*polygon added: True"
echo "--- over-the-air update"
export SPARKY_SETTINGS_FILE='Z:\tmp\ota.ini'
SPARKY_SELFCHECK_UPDATE_URL=http://127.0.0.1:8899 $PY $APP selfcheck 2>&1 | grep -o "installed pack [^ |]*"
$PY $APP selfcheck 2>&1 | grep -o "running pack [^ |]*"
echo "--- portable launcher and local data"
unset SPARKY_SETTINGS_FILE
wine cmd /c 'Z:\w\Sparky-Portable\Sparky-console.bat selfcheck' 2>&1 | grep "Sparky" | tail -1
wine cmd /c 'Z:\w\Sparky-Portable\Sparky-console.bat selfcheck ui Z:\w\shot-portable.png' 2>&1 | grep 'lines drawn'
wine cmd /c 'Z:\w\Sparky-Portable\Sparky-console.bat selfcheck maker Z:\w\shot-maker-portable.png' 2>&1 | tee /w/maker-portable.raw.log | grep '^Maker .*CAD: OpenCascade | physics: MuJoCo .*hardware step: ok.*polygon added: True'
test -d /w/Sparky-Portable/userdata
test -f /w/Sparky-Portable/pkgs/assets/fonts/Figtree.ttf
test -f /w/Sparky-Portable/pkgs/examples/Learn/draw/first-line.spark
echo "portable assets and local data: ok"
echo "--- installer registration (Wine)"
timeout 240 xvfb-run -a wine /w/Sparky-Setup.exe /S /CurrentUser /D=C:\\SparkyTest >/w/sparky-install.log 2>&1 || { cat /w/sparky-install.log; exit 1; }
wine reg query 'HKCU\Software\Classes\.spark' /ve | grep 'Sparky.Program'
wine reg query 'HKCU\Software\Classes\Sparky.Program\shell\open\command' /ve | grep 'Sparky.launch.pyw'
echo "Windows installer file associations: ok (Wine)"
