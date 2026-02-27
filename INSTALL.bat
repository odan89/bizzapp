@echo off
chcp 65001 >nul
title تثبيت مدير الأعمال
color 0A

echo.
echo ╔══════════════════════════════════════════╗
echo ║      مدير الأعمال - بنغازي ليبيا        ║
echo ║         نظام تثبيت المتطلبات           ║
echo ╚══════════════════════════════════════════╝
echo.

:: Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [خطأ] Python غير مثبت.
    echo يرجى تنزيله من: https://www.python.org/downloads/
    echo تأكد من تحديد "Add Python to PATH" عند التثبيت
    echo.
    pause
    exit /b 1
)

echo [1/4] Python موجود ✓
echo.
echo [2/4] تثبيت المكتبات المطلوبة...
pip install -r requirements.txt --quiet
if %errorlevel% neq 0 (
    echo [خطأ] فشل تثبيت المكتبات
    pause
    exit /b 1
)
echo المكتبات مثبتة ✓
echo.
echo [3/4] إنشاء قاعدة البيانات...
python -c "from database import init_db; init_db(); print('قاعدة البيانات جاهزة')"
echo.
echo [4/4] جاهز للتشغيل!
echo.
echo ══════════════════════════════════════════
echo  لتشغيل التطبيق: انقر مرتين على RUN.bat
echo ══════════════════════════════════════════
echo.
pause
