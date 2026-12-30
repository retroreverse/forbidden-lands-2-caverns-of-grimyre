@echo off
b:\bin\bcc @G01.CFG G01.C > G01.LOG
b:\bin\bcc @G01.CFG D11.C > D11.LOG
b:\bin\bcc @G02.CFG G02.C > G02.LOG
b:\bin\bcc @G02.CFG D12.C > D12.LOG
b:\bin\bcc @G03.CFG G03.C > G03.LOG
b:\bin\bcc @G03.CFG D13.C > D13.LOG
b:\bin\bcc @G04.CFG G04.C > G04.LOG
b:\bin\bcc @G04.CFG D14.C > D14.LOG
b:\bin\bcc @G05.CFG G05.C > G05.LOG
b:\bin\bcc @G05.CFG D15.C > D15.LOG
b:\bin\bcc @G06.CFG G06.C > G06.LOG
b:\bin\bcc @G06.CFG D16.C > D16.LOG
b:\bin\bcc @G07.CFG G07.C > G07.LOG
b:\bin\bcc @G07.CFG D17.C > D17.LOG
b:\bin\bcc @G08.CFG G08.C > G08.LOG
b:\bin\bcc @G08.CFG D18.C > D18.LOG
b:\bin\bcc @G09.CFG G09.C > G09.LOG
b:\bin\bcc @G09.CFG D19.C > D19.LOG
b:\bin\bcc @G20.CFG D20.C > D20.LOG
b:\bin\bcc @G21.CFG G21.C > G21.LOG
b:\bin\bcc @G21.CFG D21.C > D21.LOG
b:\bin\bcc @G10.CFG G10.C > G10.LOG
b:\bin\bcc @G10.CFG D22.C > D22.LOG
b:\bin\implib GALIMP.LIB MAJORBBS.DEF > IMPLIB.LOG
b:\bin\implib MSGIMP.LIB GALMSG.DEF >> IMPLIB.LOG
b:\bin\implib GSBLIMP.LIB GALGSBL.DEF >> IMPLIB.LOG
b:\bin\tlink @BUILD.LNK > LINK.LOG
if errorlevel 1 goto failed
echo 0 > LINK.RC
goto done
:failed
echo 1 > LINK.RC
:done
exit
