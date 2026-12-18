# Проверка Tcl API IxNetwork 7.40 в Windows-ВМ

В Windows установлена сборка IxNetwork 7.40.929.28 GA. Главное окно IxNetwork и интерпретатор Tcl 8.5 уже открывались. Команда `package require IxTclNetwork` успешно вернула `7.40.929.28` после добавления `TclScripts/lib` в `auto_path`. Для этой проверки достаточно Windows-ВМ.

## 1. Добавить библиотеку IxTclNetwork для управления IxNetwork через Tcl

Библиотека добавляет команду `ixNet`, через которую Tcl-сценарии обращаются к IxNetwork.

### Открыть Tcl

Оставьте IxNetwork открытым. Внутри ВМ нажмите **Win+R**, введите `cmd` и нажмите **Enter**. В командной строке Windows выполните:

```cmd
where tclsh*
```

На этой ВМ команда показала `tclsh.exe` и `tclsh85.exe`. Запустите `tclsh85.exe` по полному пути:

```cmd
"C:\Program Files (x86)\Ixia\Tcl\8.5.12.0\bin\tclsh85.exe"
```

После запуска появится приглашение `%`. Команды из следующих пунктов вводите в этом же окне после `%`. В меню «Пуск» также есть ярлык **IxNetwork TCL Server**. Он пригодится на этапе проверки подключения, а команды проверки пакета вводятся в `tclsh85.exe`.

### Загрузить IxTclNetwork

```tcl
package require IxTclNetwork
```

Если команда вернула номер версии, пакет загружен. Если появился текст `can't find package IxTclNetwork`, добавьте каталог библиотек IxNetwork в пути поиска Tcl и повторите команду:

```tcl
lappend auto_path {C:/Program Files (x86)/Ixia/IxNetwork/7.40-GA/TclScripts/lib}
package require IxTclNetwork
```

Фигурные скобки сохраняют путь с пробелами как один аргумент. `auto_path` меняется только в текущем процессе Tcl. После закрытия окна эту команду нужно выполнить снова.

## 2. Разобрать ошибки

На ВМ добавление пути `API/TCL/IxTclNetwork` отработало, но `package require` снова вернул `can't find package IxTclNetwork`. Поиск в отдельном окне `cmd` подтвердил наличие `IxTclNetwork/pkgIndex.tcl` и `IxTclNetworkConnector/pkgIndex.tcl` внутри `TclScripts/lib`. Поэтому в пункте 1 добавляем общий каталог библиотек. Для поиска на другой установке выполните:

```cmd
dir /s /b "C:\Program Files (x86)\Ixia\*IxTclNetwork*"
where /r "C:\Program Files (x86)\Ixia" pkgIndex.tcl
```

- **`bad option "requre"`**. В команде опечатка. Введите `package require IxTclNetwork`, где `require` написано с `i`.
- **`can't find package IxTclNetwork` после добавления пути**. Проверьте, есть ли индекс пакетов в указанной папке:

  ```tcl
  file exists {C:/Program Files (x86)/Ixia/IxNetwork/7.40-GA/TclScripts/lib/IxTclNetwork/pkgIndex.tcl}
  ```

  `0` означает, что файла по этому пути нет. Откройте отдельное окно `cmd` и найдите фактический путь в каталоге Ixia:

  ```cmd
  where /r "C:\Program Files (x86)\Ixia" pkgIndex.tcl
  ```

  Найдите результат, относящийся к `IxTclNetwork`. В `lappend auto_path` укажите **папку**, которая содержит этот `pkgIndex.tcl`. Если подходящего результата нет, проверьте, что при установке IxNetwork выбран компонент **TCL**.

  `1` означает, что индекс существует. Проверьте, что нужная папка есть в выводе `puts $auto_path`. Если ошибка повторяется, запишите её полный текст и путь к индексу для диагностики.
- **`where tclsh*` не нашёл Tcl**. Проверьте путь к `tclsh85.exe` из пункта 1 в Проводнике. Если программа лежит в другой папке, используйте фактический путь. Если файла нет в каталоге Tcl, проверьте наличие компонента Tcl в установке.

## 3. Следующая проверка

Параметры работающего процесса подтвердили, что ярлык запускает `IxNetwork.exe` с ключом `-tclPort 8009`. Для ручного запуска из `cmd` используйте команду ниже, когда порт 8009 свободен.

```cmd
"C:\Program Files (x86)\Ixia\IxNetwork\7.40-GA\IxNetwork.exe" -tclPort 8009
```

Проверено в ВМ. После запуска через **IxNetwork TCL Server** порт 8009 перешёл в состояние `LISTENING`, а `ixNet connect 127.0.0.1 -port 8009 -version 7.40` вернул `::ixNet::OK`. Запрос списка `vport` вернул пустой список и счётчик `Virtual ports: 0`. Проверка с одним виртуальным портом описана в пункте 4.

После успешной загрузки пакета проверим подключение к экземпляру IxNetwork с тестовой конфигурацией и чтение списка виртуальных портов:

```tcl
ixNet getList [ixNet getRoot] vport
```

В обычном окне IxNetwork команда `netstat -ano -p tcp | findstr ":8009"` в `cmd` вернула пустой вывод. В меню «Пуск» Windows есть ярлык **IxNetwork TCL Server**. Запустите через него тестовый экземпляр и повторите проверку порта. Если на порту 8009 есть состояние `LISTENING`, в Tcl выполните `ixNet connect 127.0.0.1 -port 8009 -version 7.40`. После успешного подключения выполните запрос выше и сравните результат со списком портов в GUI этого экземпляра.
## 4. Проверить непустой список портов

В той же Tcl-консоли, подключённой к `127.0.0.1:8009`, выполните на пустой тестовой конфигурации ВМ:

```tcl
ixNet add [ixNet getRoot] vport
ixNet commit
set ports [ixNet getList [ixNet getRoot] vport]
puts "Virtual ports: [llength $ports]"
puts $ports
```

Проверено в ВМ. После `commit` запрос вернул `Virtual ports: 1` и идентификатор `::ixNet::OBJ-/vport:1`. `add` и `commit` меняют тестовую конфигурацию. Физический порт назначать не требуется.
