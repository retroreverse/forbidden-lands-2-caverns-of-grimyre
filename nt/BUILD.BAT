@echo off
rem Native Windows Borland C++ 5.0 (BCC32 + TLINK32) build for CPTGRIM.DLL (Worldgroup 3.x NT)
if "%BC5%"=="" set BC5=C:\BC5
if "%WGDEV%"=="" set WGDEV=C:\WGDEV
if not exist obj mkdir obj
if not exist out mkdir out
set CFLAGS=-c -3 -Od -k- -a4 -WM -D_RTLDLL -K -w- -DGCWINNT -Dbtvblk=dfablk -DBTVFILE=DFAFILE -DMSGFILE=HMCVFILE -Dfar= -D_far= -D__far= -Dnear= -Dhuge= -D_loadds=
for %%f in (G01 D11 G02 D12 G03 D13 G04 D14 G05 D15 G06 D16 G07 D17 G08 D18 G09 D19 D20 G21 D21 G10 D22) do (
    %BC5%\BIN\BCC32 %CFLAGS% -I. -I..\dos -I%WGDEV%\INC -I%BC5%\INCLUDE -oobj\%%f.obj ..\dos\%%f.C
    if errorlevel 1 exit /b 1
)
%BC5%\BIN\BCC32 %CFLAGS% -I. -I..\dos -I%WGDEV%\INC -I%BC5%\INCLUDE -oobj\wg3_compat.obj wg3_compat.c
if errorlevel 1 exit /b 1
%BC5%\BIN\TLINK32 -V3.10 -Tpd -ap -m -s -L%BC5%\LIB %BC5%\LIB\C0D32.OBJ obj\G01.obj+obj\D11.obj+obj\G02.obj+obj\D12.obj+obj\G03.obj+obj\D13.obj+obj\G04.obj+obj\D14.obj+obj\G05.obj+obj\D15.obj+obj\G06.obj+obj\D16.obj+obj\G07.obj+obj\D17.obj+obj\G08.obj+obj\D18.obj+obj\G09.obj+obj\D19.obj+obj\D20.obj+obj\G21.obj+obj\D21.obj+obj\G10.obj+obj\D22.obj+obj\wg3_compat.obj,out\CPTGRIM.DLL,out\CPTGRIM.MAP,%BC5%\LIB\CW32MTI.LIB+%BC5%\LIB\IMPORT32.LIB+%WGDEV%\LIB\wgserver.lib+%WGDEV%\LIB\galgsbl.lib+%WGDEV%\LIB\galme.lib,CPTGRIM.DEF
if errorlevel 1 exit /b 1
if exist CPTGTXT.MSG %WGDEV%\BIN\WGSMSX.EXE CPTGTXT.MSG
if exist CPTGRMS.MSG %WGDEV%\BIN\WGSMSX.EXE CPTGRMS.MSG
echo Built out\CPTGRIM.DLL
