@echo off
chcp 65001 >nul
title مدير الأعمال
color 0B

echo.
echo ══════════════════════════════════════════
echo    مدير الأعمال - جاري التشغيل...
echo ══════════════════════════════════════════
echo.
echo سيتم فتح التطبيق في نافذة المتصفح تلقائياً
echo لإيقاف التطبيق: أغلق هذه النافذة
echo.

python main.py

if %errorlevel% neq 0 (
    echo.
    echo [خطأ] فشل تشغيل التطبيق
    echo تأكد من تشغيل INSTALL.bat أولاً
    pause
)
