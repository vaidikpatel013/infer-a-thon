set shell := ["powershell.exe", "-NoLogo", "-Command"]

up:
    .\scripts\munim.ps1 up

down:
    .\scripts\munim.ps1 down

test:
    .\scripts\munim.ps1 test

demo:
    .\scripts\munim.ps1 demo

reset-demo:
    .\scripts\munim.ps1 reset-demo

eval:
    .\scripts\munim.ps1 eval
