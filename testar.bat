@echo off
rem Roda os testes com o Python do QGIS. Informe outra pasta do QGIS em QGIS_DIR se preciso.
if "%QGIS_DIR%"=="" set "QGIS_DIR=C:\Program Files\QGIS 3.40.9"
cd /d "%~dp0testes"
call "%QGIS_DIR%\bin\python-qgis-ltr.bat" -m unittest %*
