# qidian-modbus-telemetry Specification

## Purpose

Периодическое чтение QDY30A через библиотеку и датчики телеметрии Home Assistant: основное
измеренное значение, его единица и `device_class`, дополнительные диагностические датчики.

## Requirements

### Requirement: Опрос State и Settings через библиотеку

Интеграция SHALL опрашивать `State` с периодом из опций записи (по умолчанию 15 секунд,
допустимо 5–300). `Settings` MUST читаться при первом обновлении и затем в рамках обновления
State, если с предыдущего успешного чтения Settings прошло не менее 60 секунд. Отдельного
таймера и обновления Settings чаще State MUST NOT быть. Чтение MUST идти через
`qidian-modbus-library==0.1.0`; собственный разбор регистров MUST NOT использоваться.

#### Scenario: Первое обновление

- **WHEN** координатор выполняет первое обновление после загрузки записи
- **THEN** он читает сначала Settings, затем State

#### Scenario: Настройка периода State

- **WHEN** в опциях сохранён период State 60 секунд
- **THEN** State читается каждые 60 секунд, а Settings — при первом обновлении и затем на
  каждом обновлении, прошедшем не менее минуты с предыдущего успешного чтения Settings

#### Scenario: Settings не чаще раза в минуту

- **WHEN** после успешного чтения Settings прошло 45 секунд и наступил очередной опрос State
- **THEN** этот опрос читает только State, Settings не читаются

#### Scenario: State реже минуты

- **WHEN** период State равен 300 секундам
- **THEN** Settings читаются при каждом обновлении State, то есть раз в пять минут, а не
  отдельным таймером между ними

#### Scenario: Неудачное повторное чтение Settings

- **WHEN** Settings успешно прочитаны при загрузке, а последующее их чтение завершилось ошибкой
- **THEN** остаются последние успешные Settings, а сущности не переходят в `unavailable`
  и на следующем обновлении State чтение Settings повторяется

### Requirement: Основной датчик измеренного значения

Интеграция SHALL создавать включённый по умолчанию датчик с `translation_key="measurement"`,
`has_entity_name=true` и `unique_id` из идентификатора записи и стабильного ключа. Его значение
MUST быть `state.value`; при `None` состояние MUST быть `unknown`. `state_class` — `measurement`.

#### Scenario: Основное значение

- **WHEN** при `decimal_places = 1` библиотека вернула `value_int = 17`, `state.value = 1.7`
- **THEN** датчик показывает 1.7 в единице из прочитанных Settings

#### Scenario: Значение ещё нельзя вычислить

- **WHEN** библиотека вернула `state.value = None`
- **THEN** датчик находится в состоянии `unknown`, а не показывает 0

### Requirement: Сведения об устройстве

Основной датчик SHALL принадлежать устройству с идентификатором `(DOMAIN, entry_id)`,
производителем `Anhui Qidian Automation Technology Co., Ltd.` и моделью `Pressure/Level Sensor`.
Имя устройства SHALL совпадать с названием записи. Интеграция MUST NOT выдумывать серийный
номер или версию прошивки, которых нет в протоколе.

#### Scenario: Карточка устройства

- **WHEN** запись загружена и датчик доступен
- **THEN** карточка показывает производителя `Anhui Qidian Automation Technology Co., Ltd.` и
  модель `Pressure/Level Sensor` без версии прошивки и серийного номера

### Requirement: Единицы давления по Settings

Для `settings.unit` `KPA`, `PA`, `BAR`, `MBAR`, `PSI`, `INH2O`, `MMHG`, `INHG`, `ATM` датчик SHALL
иметь `device_class=pressure` и единицу соответственно `kPa`, `Pa`, `bar`, `mbar`, `psi`, `inH₂O`,
`mmHg`, `inHg`, `atm`. Для `MPA`, `KGCM2`, `MH2O`, `MMH2O`, `MHG`, `TORR` `device_class` MUST
быть `None` при единицах `MPa`, `kgf/cm²`, `mH₂O`, `mmH₂O`, `mHg`, `Torr`.

#### Scenario: Давление в kPa

- **WHEN** в Settings прочитан код единицы 1 (`KPA`)
- **THEN** основной датчик имеет `device_class=pressure` и `native_unit_of_measurement=kPa`

#### Scenario: Давление inH2O

- **WHEN** в Settings прочитан код 9 (`INH2O`)
- **THEN** датчик имеет `device_class=pressure` и единицу `inH₂O`

#### Scenario: Неподдерживаемая классом единица

- **WHEN** в Settings прочитан код 7 (`MH2O`)
- **THEN** датчик показывает единицу `mH₂O`, но его `device_class` равно `None`

### Requirement: Единицы длины, массы, температуры и pH

Для `M`, `CM`, `MM` датчик SHALL иметь `device_class=distance` и единицы `m`, `cm`, `mm`;
для `KG` — `weight` и `kg`; для `CELSIUS`, `FAHRENHEIT` — `temperature` и `°C`, `°F`;
для `PH` — `pH` и `native_unit_of_measurement=None`. Для `H2O_UNSPECIFIED` и `EMPTY` и единица,
и `device_class` MUST быть `None`.

#### Scenario: Уровень в сантиметрах

- **WHEN** в Settings прочитан код 17 (`CM`)
- **THEN** основной датчик имеет `device_class=distance` и единицу `cm`

#### Scenario: pH без единицы

- **WHEN** в Settings прочитан код 21 (`PH`)
- **THEN** датчик имеет `device_class=ph` и не имеет единицы измерения

#### Scenario: Пустая единица

- **WHEN** в Settings прочитан код 23 (`EMPTY`)
- **THEN** основной датчик имеет `None` в единице и `device_class`, но остаётся числовым

### Requirement: Дополнительные диагностические датчики

Интеграция SHALL создавать датчики `value_int` и `value_float` с категорией `diagnostic`,
выключенные по умолчанию, с уникальными идентификаторами из записи и ключа. `value_int` MUST
брать `state.value_int` без единицы, `device_class` и `state_class`. `value_float` MUST брать
`state.value_float` с единицей и `device_class` основного датчика и `state_class=measurement`.

#### Scenario: Сырые датчики выключены по умолчанию

- **WHEN** запись настроена впервые
- **THEN** обе сущности существуют в реестре, но выключены и помечены как диагностические

#### Scenario: Включённый сырой датчик

- **WHEN** пользователь включает `value_int` и устройство вернуло `value_int = -12`
- **THEN** датчик показывает `-12` без единицы измерения

### Requirement: Недоступность и восстановление без перезапуска

После трёх последовательных неудачных чтений State сущности SHALL становиться `unavailable`.
Успешный опрос MUST возвращать их к актуальным значениям без перезагрузки записи. Значение 0
при успешном чтении MUST оставаться доступным значением, а потеря связи MUST NOT закрывать
общее соединение `modbus`.

#### Scenario: Устройство перестало отвечать

- **WHEN** три последовательных опроса State завершились ошибкой
- **THEN** датчики становятся `unavailable`, запись не перезагружается

#### Scenario: Связь вернулась

- **WHEN** после периода недоступности очередное чтение State успешно
- **THEN** датчики снова показывают актуальные значения без действий пользователя

#### Scenario: Устройство сообщает ноль

- **WHEN** чтение State успешно, а `state.value` равно 0
- **THEN** основной датчик доступен и показывает 0
