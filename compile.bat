@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Сборка «Вечный календарь» в один exe...
python -m PyInstaller --noconfirm --clean PerpetualCalendar.spec
if errorlevel 1 (
    echo.
    echo ОШИБКА: сборка не удалась.
    echo.
    echo Проверьте: pip install pyinstaller
    pause
    exit /b 1
)
echo.
echo Готово: dist\Вечный календарь.exe
echo Проверка: dist\Вечный календарь.exe --selftest
pause
