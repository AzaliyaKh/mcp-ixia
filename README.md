# IxNetwork 7.40 MCP

Проверка на ПК коллеги с реальным стендом описана в [инструкции для XM12](XM12_CHECK.md).

Локальный MCP-сервер для Windows с одним инструментом `list_ports`. Он читает идентификаторы виртуальных портов из текущей конфигурации IxNetwork через Tcl. Вызов без параметров возвращает, например, `{"ports":["::ixNet::OBJ-/vport:1"]}`. Пустая конфигурация возвращает `{"ports":[]}`, а сбой подключения передаётся как ошибка MCP.

## Проверка на Windows без ИИ

1. Скопируйте `server.py`, `list_ports.tcl` и `requirements.txt` в одну локальную папку Windows. Нужен Python 3.10 или новее.
2. Запустите **IxNetwork TCL Server** на порту 8009. Подготовка Tcl и команды для тестовой конфигурации описаны в [инструкции](IXNETWORK_TCL_SETUP.md).
3. Откройте `cmd` в папке проекта и установите зависимость. На тестовой ВМ файлы лежат в `Desktop\mcp`.

   ```cmd
   cd /d "%USERPROFILE%\Desktop\mcp"
   python --version
   python -m pip install -r requirements.txt
   ```

4. Запустите MCP Inspector из той же папки. Для него нужен Node.js.

   ```cmd
   npx @modelcontextprotocol/inspector python "%CD%\server.py"
   ```

5. В Inspector выберите **STDIO → Connect → Tools → List Tools** затем выберите **list_ports** и нажмите **Execute Tool**. Inspector запускает Python-процесс сам. Для тестовой конфигурации с одним портом проверьте, что `ports` содержит его идентификатор.

Если `python --version` выводит только `Python`, проверьте `where python`. Путь только через `WindowsApps` указывает на ярлык. Установите Python, добавьте его в PATH и откройте новое окно `cmd`.

Сервер использует пути к Tcl и библиотекам из проверенной Windows-ВМ. Для другой установки задайте `IXNETWORK_TCLSH` (путь к `tclsh85.exe`) и `IXNETWORK_TCL_LIB` (каталог `TclScripts/lib`) перед запуском Inspector. Подключение IxNetwork использует адрес `127.0.0.1:8009`.

Общий MCP-сервис с именованными подключениями запланирован отдельным этапом.

## Результат проверки в Windows-ВМ

MCP Inspector подключился по STDIO и успешно вызвал `list_ports`. В структурированном ответе получен `{"ports":["::ixNet::OBJ-/vport:1"]}`. Это тот же идентификатор, который вернул прямой Tcl-запрос к тестовой конфигурации.

Проверка с пустой конфигурацией также прошла через Inspector. Вызов завершился со статусом `OK` и вернул `{"ports":[]}`. Проверка недоступного Tcl Server ещё предстоит.
