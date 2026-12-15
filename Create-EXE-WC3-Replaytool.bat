@echo off
setlocal EnableExtensions
title WC3-Replaytool - EXE erstellen
rem ---------------------------------------------------------------------------
rem  Baut aus WC3-Replaytool.pyw eine eigenstaendige WC3-Replaytool.exe (laeuft ohne Python)
rem  und legt auf dem Desktop einen sauberen Ordner "WC3-Replaytool" an:
rem    WC3-Replaytool.exe + Icons, Preise, Namen, Einstellungen aus deinem bisherigen Tool-Ordner.
rem  Der bisherige Tool-Ordner wird NICHT veraendert.
rem ---------------------------------------------------------------------------

rem Quellordner: dort, wo diese .bat liegt - sonst C:\Tools\WC3-Replaytool
set "SRC=%~dp0"
if not exist "%SRC%WC3-Replaytool.pyw" set "SRC=C:\Tools\WC3-Replaytool\"
if not exist "%SRC%WC3-Replaytool.pyw" (
    echo WC3-Replaytool.pyw wurde nicht gefunden.
    echo Bitte diese .bat in den Ordner mit WC3-Replaytool.pyw legen.
    goto fehler
)

rem Desktop-Pfad (funktioniert auch mit OneDrive-Desktop)
for /f "usebackq delims=" %%D in (`powershell -NoProfile -Command "[Environment]::GetFolderPath('Desktop')"`) do set "DESK=%%D"
if not defined DESK set "DESK=%USERPROFILE%\Desktop"
set "DEST=%DESK%\WC3-Replaytool"
set "WORK=%TEMP%\WC3-Replaytool-Build"

rem Python suchen - bevorzugt eine Version, die PyInstaller sicher unterstuetzt
set "PY="
for %%V in (3.13 3.12 3.11 3.14) do (
    if not defined PY (
        py -%%V -c "pass" >nul 2>nul && set "PY=py -%%V"
    )
)
if not defined PY (
    where py >nul 2>nul && set "PY=py"
)
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo Python wurde nicht gefunden. Zum EINMALIGEN Bauen wird Python benoetigt.
    goto fehler
)

echo.
echo Quelle:  %SRC%
echo Ziel:    %DEST%
echo Python:  %PY%
echo.
echo [1/4] PyInstaller, Pillow und pystray installieren/aktualisieren ...
%PY% -m pip install --upgrade --quiet pyinstaller pillow pystray
if errorlevel 1 goto fehler

echo.
echo [2/4] EXE bauen (dauert 1-2 Minuten) ...
set "ICON="
if exist "%SRC%WC3-Replaytool.ico" set ICON=--icon "%SRC%WC3-Replaytool.ico"
if exist "%WORK%" rmdir /s /q "%WORK%"
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name WC3-Replaytool %ICON% ^
    --hidden-import PIL.BlpImagePlugin --hidden-import PIL.DdsImagePlugin --hidden-import PIL.TgaImagePlugin ^
    --hidden-import PIL.PngImagePlugin --hidden-import pystray._win32 ^
    --distpath "%WORK%\dist" --workpath "%WORK%\build" --specpath "%WORK%" "%SRC%WC3-Replaytool.pyw"
if errorlevel 1 goto fehler

echo.
echo [3/4] Ordner auf dem Desktop anlegen ...
if not exist "%DEST%" mkdir "%DEST%"
copy /y "%WORK%\dist\WC3-Replaytool.exe" "%DEST%\" >nul
if errorlevel 1 (
    echo Die EXE konnte nicht kopiert werden - laeuft WC3-Replaytool.exe gerade? Bitte schliessen.
    goto fehler
)
if exist "%SRC%WC3-Replaytool.ico" copy /y "%SRC%WC3-Replaytool.ico" "%DEST%\" >nul

echo.
echo [4/4] Icons, Preise, Namen und Einstellungen uebernehmen ...
rem Icons: nur fehlende/neuere Dateien kopieren
if exist "%SRC%WC3-Replaytool_IconCache" robocopy "%SRC%WC3-Replaytool_IconCache" "%DEST%\WC3-Replaytool_IconCache" /E /XO /NFL /NDL /NJH /NJS /NP >nul
rem Daten: vorhandene Dateien im Zielordner bleiben unangetastet (z. B. beim erneuten Bauen)
for %%F in (Settings Names Prices GameData Notes Einstellungen Namen Preise Spieldaten) do (
    if exist "%SRC%WC3-Replaytool_%%F.json" if not exist "%DEST%\WC3-Replaytool_%%F.json" (
        copy /y "%SRC%WC3-Replaytool_%%F.json" "%DEST%\" >nul
        echo    WC3-Replaytool_%%F.json
    )
)

rem Aufraeumen
rmdir /s /q "%WORK%" >nul 2>nul

echo.
echo ===========================================================================
echo  Fertig!  Der Ordner liegt hier:
echo    %DEST%
echo.
echo  - WC3-Replaytool.exe starten (Python wird dafuer nicht mehr benoetigt).
echo  - Fuer einen anderen PC: einfach den ganzen Ordner kopieren.
echo  - Desktop-Verknuepfung zur EXE: im Tool unter Settings neu erstellen lassen.
echo ===========================================================================
echo.
explorer "%DEST%"
pause
exit /b 0

:fehler
echo.
echo Es ist ein Fehler aufgetreten. Bitte die Meldungen oben abfotografieren/kopieren.
pause
exit /b 1
