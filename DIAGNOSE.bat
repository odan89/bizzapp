@echo off
cd /d "%~dp0"
echo ==========================================
echo  DIAGNOSTIC - Which files are being used?
echo ==========================================
echo.
echo Current folder: %CD%
echo.
echo main.py location:
where python
echo.
echo Checking main.py content (first 5 lines):
python -c "f=open('main.py');[print(l,end='') for _,l in zip(range(5),f)]"
echo.
echo.
echo Checking if health has customer_routes:
python -c "
import subprocess, sys
content = open('main.py').read()
if 'customer_routes' in content:
    print('NEW main.py detected - has customer_routes debug')
else:
    print('OLD main.py - missing customer_routes debug!')
    print('You are editing the WRONG folder!')
    print('This bat file is in:', __import__('os').getcwd())
"
echo.
echo ==========================================
pause
