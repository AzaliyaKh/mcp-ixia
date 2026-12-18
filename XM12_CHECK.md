# Проверка list_ports на ПК коллеги с XM12

Проводите проверку на Windows-ПК с IxNetwork 7.40. Скопируйте `server.py`, `list_ports.tcl` и `requirements.txt` в отдельную локальную папку, например `%USERPROFILE%\Desktop\mcp`. Для установки зависимостей нужен Python 3.10 или новее, для Inspector — Node.js с `npx`.

## 1. Проверить пути к Tcl

Откройте **cmd** и выполните:

```cmd
where tclsh85.exe
where /r "C:\Program Files (x86)\Ixia" tclsh85.exe
where /r "C:\Program Files (x86)\Ixia" IxTclNetwork.tcl
where /r "C:\Program Files (x86)\Ixia" IxNetwork.exe
```

Для библиотеки нужен результат из каталога IxNetwork 7.40. Проверьте, что рядом с `IxTclNetwork.tcl` есть `pkgIndex.tcl`. В `IXNETWORK_TCL_LIB` укажите общий каталог `TclScripts\lib`, внутри которого находится папка `IxTclNetwork`. Подставьте фактические пути, если установка отличается.

```cmd
set "IXNETWORK_TCLSH=C:\Program Files (x86)\Ixia\Tcl\8.5.12.0\bin\tclsh85.exe"
set "IXNETWORK_TCL_LIB=C:\Program Files (x86)\Ixia\IxNetwork\7.40-GA\TclScripts\lib"
```

Эти переменные действуют в текущем окне cmd. Из него же запускайте Inspector. При вызове инструмента Tcl-скрипт сам добавит каталог в `auto_path` и выполнит `package require IxTclNetwork`.

## 2. Проверить, запустить или остановить IxNetwork Tcl Server

Если коллега уже работает в нужной конфигурации, проверьте, слушает ли её экземпляр Tcl-порт. В **PowerShell** выведите параметры запуска и слушающие TCP-порты каждого процесса IxNetwork:

```powershell
Get-CimInstance Win32_Process -Filter "Name='IxNetwork.exe'" | ForEach-Object {
    $_ | Select-Object ProcessId, CommandLine | Format-List
    Get-NetTCPConnection -OwningProcess $_.ProcessId -State Listen -ErrorAction SilentlyContinue |
        Select-Object LocalAddress, LocalPort, OwningProcess
}
```

Найдите `-tclPort` в командной строке процесса и проверьте, что тот же PID слушает этот порт. Для порта 8009 также можно выполнить в cmd `netstat -ano -p tcp | findstr ":8009"` и сверить PID в строке `LISTENING`.

- **Запуск через ярлык.** Когда коллега закончит работу, откройте **IxNetwork TCL Server** из меню «Пуск». В проверенной ВМ ярлык использовал порт 8009. У коллеги проверьте фактический порт командами выше.
- **Запуск с заданным портом.** Выберите свободный порт, например 8010, и выполните в cmd команду ниже. При необходимости подставьте найденный путь к `IxNetwork.exe`. После запуска проверьте порт и откройте нужную конфигурацию именно в этом экземпляре. Согласуйте с коллегой открытие конфигурации и действия с портами, которые предлагает GUI.
- **Остановка.** Tcl Server работает внутри `IxNetwork.exe`. Чтобы остановить слушатель, сохраните работу при необходимости и штатно закройте окно соответствующего экземпляра IxNetwork. На рабочем ПК делайте это после завершения тестов коллеги. Повторите проверку порта, чтобы убедиться, что слушатель остановился.

```cmd
"C:\Program Files (x86)\Ixia\IxNetwork\7.40-GA\IxNetwork.exe" -tclPort 8010
```

В окне cmd для MCP задайте **фактический** порт нужного экземпляра. Пока коллега ведёт тест, используйте его уже работающий Tcl Server по согласованию или отложите проверку.

```cmd
set "IXNETWORK_PORT=8010"
```

Если используете исходный порт, задайте `IXNETWORK_PORT=8009`. MCP обращается к `127.0.0.1` на выбранном порту.

## 3. Запустить MCP через виртуальное окружение

В том же cmd, где заданы пути и порт, перейдите в папку проекта. При необходимости замените путь. Проверьте, что `python --version` выводит номер версии 3.10 или новее.

```cmd
cd /d "%USERPROFILE%\Desktop\mcp"
python --version
python -m venv .venv
".venv\Scripts\python.exe" -m pip install -r requirements.txt
npx @modelcontextprotocol/inspector "%CD%\.venv\Scripts\python.exe" "%CD%\server.py"
```

Окружение создаётся один раз на этом ПК. Inspector сам запускает `server.py` через Python из `.venv` по STDIO. Команда активации окружения при таком запуске не нужна.

## 4. Сверить результат с IxNetwork

1. В Inspector подключитесь к серверу по **STDIO** и откройте **Tools → list_ports → Execute Tool**.
2. Откройте **Structured Output** и сравните количество виртуальных портов с GUI того же экземпляра IxNetwork. Список `ports` содержит идентификаторы виртуальных портов текущей конфигурации.
3. Если получен пустой список при наличии портов в GUI, проверьте PID, порт и открытую конфигурацию. Если получена ошибка подключения, проверьте, что указанный порт слушает IxNetwork.

На XM12 для этой проверки выполняйте только чтение через `list_ports`. Зафиксируйте число портов в GUI и результат Inspector.
