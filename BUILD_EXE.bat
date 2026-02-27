@echo off
chcp 65001 >nul
title بناء ملف EXE
echo.
echo ══════════════════════════════════════════
echo    بناء ملف EXE للتوزيع
echo ══════════════════════════════════════════
echo.
echo [1/2] تثبيت PyInstaller...
pip install pyinstaller --quiet

echo [2/2] بناء الملف التنفيذي...
pyinstaller bizapp.spec --clean --noconfirm

echo.
echo ══════════════════════════════════════════
if exist "dist\مدير_الاعمال" (
    echo  ✅ تم البناء بنجاح!
    echo  الملفات موجودة في: dist\مدير_الاعمال\
    echo  انسخ هذا المجلد كاملاً للعميل
) else (
    echo  ❌ فشل البناء - راجع الأخطاء أعلاه
)
echo ══════════════════════════════════════════
echo.
pause
