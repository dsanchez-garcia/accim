# Cómo ha cambiado el código de accim en la versión 1.2.0

Guía de los cambios del código de la rama `v1.2.0` respecto a accim 1.1.0, para quien mantiene accim; no es
documentación de uso. Recoge las propuestas del bloque A de `notes/PROPUESTAS_MEJORAS_post_1.1.0_v01.md` y `_v02.md`
(índices de confort derivados del PMV; archivos del autor, en git desde el commit `e238dad`) que el autor pidió para
esta versión: las P1, A2, A1 y A5, en este orden; y después D2 (sección 7), que el autor incluyó en la 1.2.0 el
2026-11-09 con E2 y E1, y las demás propuestas de la v03 (`notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md`), en el orden
del autor (`notes/COPILOT_BRIEF_v1.2.0_v01.md`): E1 (sección 8), E2 (sección 9), A3 (sección 10), B1 (sección 11),
B5 (sección 12), C1 (sección 13), D1 (sección 14), B2 (sección 15), B3 (sección 16), B4 (sección 17), C2 (sección
18), E4 (sección 19), A4 (sección 20) y A6 (sección 21); y, al final, lo que faltaba de D2: las salidas opcionales
del ACCIS y del ATHB en `Table` (sección 22). Después, las tareas de la revisión independiente de la 1.2.0
(`notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md`, §7), en el orden del autor: G1 (sección 23) y las siguientes; y, en
la tercera sesión, las tareas S1 a S5 de `notes/COPILOT_SIGUIENTE_SESION.md` y las correcciones de su auditoría de la
segunda sesión (sección 38 y las siguientes).

Lo que ya está en otros documentos no se repite aquí:

- `CHANGELOG.md` (sección Unreleased): los cambios que ve el usuario.
- `docs/source/4_detailed use.md`, secciones 4.2.2, 4.2.3, 4.2.4, 4.2.5, 4.2.6, 4.3.1, 4.5.1, 4.6.1, 4.7.3, 4.7.4,
  4.7.5, 4.8, 4.8.1, 4.9, 4.9.1 y 4.9.2: el uso.
- `DEVLOG.md`: el registro del trabajo, con cómo se comprobó.
- `notes/decisions.md`: las decisiones y sus motivos.

## 1. En resumen

- **A2.** Las consignas basadas en el PMV comparten un motor, `accim.sim.pmv_index`: `apply_apmv_setpoints` llama a
  `apply_pmv_index_setpoints(index='apmv')`, y la nueva `apply_pmv_setpoints`, a `apply_pmv_index_setpoints(index='pmv')`.
  Los IDF del aPMV no cambian (sección 2).
- **A1.** El ePMV de Fanger y Toftum (2002) es el tercer índice del motor (`'epmv'`), con `apply_epmv_setpoints`, su
  corrección del metabolismo opcional, el tipo de parámetros `'epmv setpoints'` del paramétrico y la pestaña de la GUI
  para los tres índices (sección 3). El cuaderno How-to está ejecutado, y su página, en las How-to Guides.
- **A5.** `set_pmv_input_parameters` admite la actividad y la vestimenta por estación (una `Schedule:Compact` alineada
  con la estación de refrigeración de las consignas) y el modelo dinámico de vestimenta de ASHRAE 55
  (`'dynamic_ashrae55'`), y cada llamada escribe de nuevo sus schedules; `accim.sim.people.set_clothing_method` pone
  cualquiera de los tres métodos de la vestimenta de EnergyPlus (sección 4).
- **D2.** `Table` lee los CSV de los IDF con consignas basadas en el PMV (`<IDF>[<EPW>.csv`), promedia en el tiempo sus
  salidas (menos las horas), no toma la actividad corregida por una energía y da a las salidas de las zonas el nombre
  de su zona, con valores de bloque y de edificio, que las figuras distinguen (sección 7).
- **E1.** `accim.sim.preview` calcula las consignas del ACCIS sin EnergyPlus: ejecuta con el intérprete de Erl de
  accim los programas EMS de las consignas (`accim.utils.get_setpoint_ems_programs`) en cada paso de tiempo de un EPW,
  con las medias móviles exteriores que calcula EnergyPlus, que reproduce exactamente (`energyplus_running_means`); y
  da las temperaturas exteriores de referencia de las normas (`outdoor_metrics`). Coincide con EnergyPlus 25.1 a la
  precisión de la máquina (sección 8).
- **E2.** `verify_accim_simulation` comprueba lo que calcula el EMS: el índice de cada zona de las consignas basadas
  en el PMV y la corrección del metabolismo del ePMV, con el PMV del paso anterior (salidas por paso de tiempo), y, con
  `epw`, las consignas de cada zona de los IDF de `AddAccis` frente a `compute_setpoints` (sección 9).
- **A3.** El aPMV admite los coeficientes adaptativos de un catálogo (`accim.constants.APMV_ADAPTIVE_COEFFICIENTS`:
  Yao 2009, GB/T 50785-2012 y los λN de Zhang 2024, estos con aviso) y elegirlos por el signo del PMV
  (`adaptive_coefficient_by='pmv_sign'`), además de por la estación (sección 10).
- **B1.** El modelo personalizado elige su temperatura exterior de referencia (`custom_outdoor_metric`): las medias de
  EnergyPlus o las de EN 16798-1 (B.1, B.2), ASHRAE 55 (n días), la media diaria, la mensual del EPW y la Te,ref de la
  ATG, calculadas en Erl sin `TrendVariable`, solo en los IDF que las usan (sección 11).
- **B5.** Suelo de la consigna de calefacción y techo de la de refrigeración (`heating_setpoint_floor`,
  `cooling_setpoint_ceiling`; los valores de la tabla B.2 de EN 16798-1 en `accim.constants.EN16798_TABLE_B2`), para
  todas las normas y modos de confort, salvo las consignas basadas en el PMV (D5); y las horas ocupadas por debajo de
  unas temperaturas (`report_hours_below`, salidas `HoursBelow_<T>_<zona>`). Solo los IDF que los usan cambian
  (sección 12).
- **C1.** El paramétrico varía la vestimenta, la actividad y la velocidad del aire (con las consignas basadas en el
  PMV, avisando fuera de los rangos de ISO 7730:2025 §4), la métrica exterior del modelo personalizado y el suelo y el
  techo de las consignas, con una clase para cada parámetro (sección 13).
- **D1.** Los indicadores de disconfort de largo plazo de CEN/TR 16798-2 (anexo D, métodos A, B y C; anexo E,
  tabla E.1) en `accim.data.postprocessing.long_term_discomfort`, y los de los métodos A y B de cada simulación, zona
  y edificio con `Table(long_term_indicators=True)` (sección 14).
- **B2.** El modelo personalizado admite varios regímenes (`custom_regimes`, una lista de `CustomRegime`), cada uno
  con sus coeficientes y la condición en que se aplica (siempre, estación, HVAC apagado o encendido en modo mixto, o la
  métrica exterior por debajo, por encima o entre dos valores); el programa `SelectCustomRegime_<zona>` pone las
  entradas del modelo del primero que se cumple, y la salida `CustomRegime_<zona>` dice cuál (sección 15).
- **B3.** Normas de confort definidas por sus datos (`ComfortStandardDefinition`, en YAML con
  `load_comfort_standards`), con números ≥ 100: accim añade sus ramas al final de las cadenas de las normas integradas,
  que no cambian, y sus subprogramas, y `AddAccis`, `modify_accis`, el código EMS (con su evidencia),
  `compute_setpoints`, la verificación, el paramétrico y la GUI las toman como las integradas; ejemplos de JPN Aqilah
  2025 y de Qatar (este, incompleto) y un cuaderno How-to (sección 16).
- **B4.** JPN Aqilah 2025 es la norma integrada 23 (`0,38·RMOT + 16,9`, de 5 a 30 °C, ±2,0 K (80) y ±1,5 K (90),
  estáticas de 20/28 °C, elección del usuario por D2), con su código al final de las cadenas, de modo que los IDF de
  las demás normas no cambian; los modelos con el código de todas las normas lo incluyen (sección 17).
- **C2.** Con `report_long_term_discomfort=True`, el EMS cuenta en cada paso de tiempo los indicadores de largo plazo
  de los métodos A y B de CEN/TR 16798-2 (horas ocupadas y grados-hora por encima de la consigna de refrigeración y por
  debajo de la de calefacción sin la tolerancia) de cada zona y del edificio, y el paramétrico los lee con los
  reductores `hours_outside_range` y `degree_hours`; `deviation_constraint_bound` da la cota de una restricción con la
  tabla E.1; el método C queda pendiente del autor (sección 18).
- **E4.** `morph_epws(engine='pyfwg')` ejecuta el Future Weather Generator global a través de pyfwg
  (`pyfwg.morph_epw_global`, versiones 3, 4 y 5 de la herramienta), con los mismos nombres de los EPW futuros que
  con Java (el motor por defecto, que no cambia); el extra `accim[weather]` instala pyfwg y pyweatherfiles; el
  cuaderno espera al jar de la herramienta (sección 19).
- **A4.** Las consignas del balance térmico adaptativo (ATHB): `apply_athb_setpoints` prepara un modelo con el
  ACCIS y devuelve un gancho del backend de la API de Python que, en cada paso, busca por bisección las temperaturas
  operativas cuyo ATHB_PMV (pythermalcomfort) es cada consigna y las da a los programas de consignas del ACCIS;
  `run_ep(..., hooks=[...])` solo con `backend='api'`; el extra `accim[comfort]` (sección 20).
- **A6.** Las consignas de la temperatura efectiva estándar (SET), con un gancho como el del ATHB que
  interpola una tabla de las consignas por humedad relativa (el SET de pythermalcomfort detiene EnergyPlus si se
  calcula en sus callbacks); las del PPD son las del PMV de `apply_pmv_setpoints` (sección 21).
- **D2, completada.** `Table` toma también las salidas opcionales del ACCIS y del ATHB (`Tout_metric`,
  `CustomRegime_<zona>`, `HoursBelow_<T>_<zona>`, las horas y grados-hora de largo plazo de las zonas y del edificio y
  `ATHB_PMV/clo/met_<zona>`): las promedia o les aplica `frequency_agg_func`, las conserva con
  `standard_outputs=True`, les da nombres de `Table` y valores de bloque y de edificio (sección 22).
- **G1 (revisión v04).** Los ganchos del ATHB y de la SET se ejecutan antes de los programas del EMS y dan sus
  consignas al ACCIS con el programa `ApplyHookSetpoints_<zona>`, justo después de SetAST: la tolerancia, el redondeo,
  el suelo y el techo, los contadores de horas (también los de largo plazo) y las salidas de las consignas de cada zona
  son ya los del gancho (sección 23).
- **G2 (revisión v04).** `energyplus_running_means` y `compute_setpoints` reproducen la PMOT de EnergyPlus con un
  periodo que empieza del 2 al 30 de enero (la media del 31 de diciembre en lugar de la del día anterior durante 30
  días), y la verificación avisa de un .stat junto al EPW (sección 24).
- **G3 (revisión v04).** El gancho de la SET calcula por bisección en los callbacks si se pide (`method='bisection'`),
  con la salida `SET_<zona>`, tras llamar a pythermalcomfort antes de cargar la API de EnergyPlus; pide las salidas de
  temperaturas y humedad de las zonas (`set_of_results`) y se sienta por defecto con 1,2 met o menos (sección 25).
- **G4 (revisión v04).** Con el archivo climático de la simulación, JPN Aqilah 2025 (23) usa la media móvil de
  EN 16798-1 con α 0,8 que calcula el EMS desde el archivo (sus consignas son las de su gemelo YAML 101 desde el
  primer día), y sin él lee el RMOT de EnergyPlus con un aviso; sus consignas estáticas son los argumentos
  `static_heating_setpoint` y `static_cooling_setpoint` (20 y 28 °C), entradas `StaticAHST` y `StaticACST` de sus zonas
  (sección 26).
- **G5 (revisión v04).** Saneamiento: `adaptive_coefficients=<clave>` da los dos λ de una entrada del catálogo y una
  clave con el número por defecto en el otro lado avisa; con `'pmv_sign'` se comprueban los signos de las consignas;
  el suelo y el techo acotan también las consignas sin tolerancia y son exactos tras el redondeo, con aviso si cruzan
  los límites de aplicabilidad (aviso sustituido en S1, sección 38); un formateador único de los números de los
  programas; el YAML de Qatar completo (102)
  carga; las categorías en orden numérico y aviso por los signos de los offsets; `fwg_add_uhi=False` con pyfwg, aviso
  con `fwg_options_ensemble=0` y limpieza tras un `ValueError`; `run_ep(processes=0)` en el proceso actual; pruebas
  que se saltan sin besos (sección 27).
- **H1 (revisión v04).** El suelo y el techo de las consignas se llaman ahora `heating_setpoint_minimum` y
  `cooling_setpoint_maximum` (entradas EMS `AHSTmin` y `ACSTmax`, parámetros `HeatingSetpointMinimum` y
  `CoolingSetpointMaximum`); los nombres anteriores funcionan como alias obsoletos (sección 28).
- **E-F1 (bloque F).** `add_thermal_comfort_model` añade el modelo Pierce a los objetos People; en un año del modelo de
  ejemplo, el SET de pythermalcomfort queda 0,045 K por debajo del de EnergyPlus de media (máximo 0,20 K) de pie y
  0,116 K (máximo 0,34 K) sentado (sección 29).
- **F1 (bloque F).** El estándar de confort 24, INT Sun2026 SET (el modelo causal de Sun, Brager y Schiavon, 2026:
  TSV = 0,11·SET − 2,6), es un gancho del SET por bisección con las entradas de los objetos People y la temperatura
  radiante media de la zona (`apply_sun2026_setpoints`); no tiene código EMS (sección 30).
- **F2 (bloque F).** El limitador de la deriva de las consignas por la historia térmica interior (`drift_mode`
  'rate' o 'window', con `max_drift_rate`, `alpha_indoor`, `delta_cool`, `delta_heat` e `initial_T_rm_in`), en Erl y
  solo en las zonas que lo piden (sección 31).
- **F3 (bloque F).** Los indicadores de la adaptación al clima interior (`Table(indoor_adaptation_indicators=True)`:
  horas en la banda causal del SET, sobreenfriamiento, T_rm_in y Tn_exp, efecto de enfriamiento) y las salidas de los
  modelos de confort de EnergyPlus (`add_thermal_comfort_outputs`), con su nombre en `Table` (sección 32).
- **H2.** T0 de `te_ref_nl` es la media de la máxima y la mínima del día completo: con el EPW, un `Schedule:File`
  (`accim.sim.schedule_files`) leído por un sensor; sin él, la del día anterior, con aviso (sección 33).
- **H3.** El disconfort de largo plazo admite un rango constante (`long_term_range=('en16798', categoría[, tipo de
  edificio])`, los límites de la tabla B.2 de EN 16798-1); las consignas basadas en el PMV cuentan el método C, las
  horas ponderadas por el PPD (`report_ppd_weighted_hours`, salida `PPD Weighted Hours_<zona>`), y el reductor
  `ppd_weighted_hours` las lee; el método C de D1 sigue el texto literal (veredicto #20); `Table` con
  `source_frequency='timestep'` conserva las salidas y agrupa los pasos en su hora (sección 34).
- **H4.** El gancho del ATHB informa de las consignas en los límites de `temperature_range` (salida
  `ATHB_saturated_<zona>` y aviso al final de la simulación), sus salidas tienen por defecto las frecuencias del modelo,
  `met` debe ser mayor que 0 y avisa fuera de 0,8–4 met y por encima de 1 m/s (sección 35).
- **H5.** Cada régimen del modelo personalizado puede tener su propia métrica exterior (`outdoor_metric`, `alpha` y
  `days` de `CustomRegime`), y una norma de confort definida por sus datos puede tener varios regímenes (clave
  `regimes` de los YAML), con el programa de los regímenes del modelo personalizado; la documentación explica el
  `CustomRegime_<zona>` promediado y la alternancia con `'hvac_off'`/`'hvac_on'` (sección 36).
- **H6.** La vestimenta puede ser una función de una temperatura exterior del EPW
  (`set_pmv_input_parameters(clothing_insulation=función, epw=..., clothing_outdoor_metric='RMOT')`), escrita como un
  `Schedule:File`; `read_epw_dry_bulb` lee los EPW como Latin-1 (sección 37).
- **S1 (tercera sesión, decisión 19).** El aviso del mínimo y el máximo de las consignas ya no los compara con
  `ACSTaul`/`AHSTall` (límites de aplicabilidad de la métrica exterior, no consignas): con el EPW, compara cada zona
  con las consignas de su modelo de confort de `compute_setpoints`, paso a paso en el periodo de simulación, y da un
  aviso por zona con el límite, la consigna extrema, el número de días y el primero (sección 38).
- **S2 (tercera sesión, decisión 20).** Las consignas estáticas del YAML de Qatar (102) son 20 y 26 °C, las de las
  oficinas de la categoría II de la tabla B.2 de EN 16798-1 (25,5 °C era la de refrigeración de la categoría I)
  (sección 39).
- **S3 (tercera sesión, decisión 13).** El estado del modo `'rate'` del limitador de la deriva es la media de las
  consignas aplicadas en los pasos ocupados del último día con ocupantes, no la consigna del último paso del día
  anterior (sección 40).
- **S4 (tercera sesión, decisión 9, provisional).** `table_indicators` del módulo de los indicadores de la adaptación
  interior da también, con `pythermalcomfort_set` (desactivado por defecto), los indicadores de la banda causal con el
  SET de pythermalcomfort, en columnas con el sufijo `_pythermalcomfort` (sección 41).
- **S5 (tercera sesión, decisiones 1, 7, 16 y 22).** Documentación y pruebas de las notas de cuatro decisiones
  aceptadas: un ejemplo de vestimenta con la temperatura de las 6:00, la ruta absoluta de los CSV de los
  `Schedule:File`, los modos 0 y 3 del estándar 24 y el retraso de un día de las medias móviles de EnergyPlus en el
  primer paso de cada día (sección 42).
- **Correcciones de la autoauditoría de la sesión 2 (tercera sesión).** Los hallazgos A1–A26 de
  `notes/attachments/autoauditoria_sesion2_v1.2.0.json` corregidos sin decisión del autor, uno por commit (sección 43).
- Las categorías del PMV y la aproximación de la corrección del metabolismo se han comprobado en ISO 7730:2025 y
  EN 16798-1:2019, y el modelo dinámico de vestimenta de A5, en Schiavon y Lee (2013) y ASHRAE 55-2020 (sección 6).
- Lo que quedaba abierto se ha comprobado: el golden master y las pruebas de EnergyPlus 26.1 y 26.2, también la de A5
  con `People:Instance` (sección 5); la corrección del metabolismo en `BeginZoneTimestepBeforeInitHeatBalance`
  (sección 3); y dónde empiezan a diferir los dos backends con los termostatos de confort (sección 2).

## 2. El motor común de los índices derivados del PMV (A2)

**Antes.** `accim/sim/apmv.py` tenía `apply_apmv_setpoints` y sus funciones auxiliares (`_ensure_infrastructure`,
`_add_apmv_sensors`, `_add_apmv_programs`, `_add_apmv_outputs`...), con el aPMV en las líneas Erl de
`_add_apmv_programs` y en los nombres de las variables, los programas y las salidas.

**Ahora.** Esas funciones están en `accim/sim/pmv_index.py`, con el mismo código salvo los nombres (`_add_sensors`,
`_add_programs`...) y el argumento `pmv_index` de las que escriben lo que depende del índice. Cada índice es un
`PmvIndex` del registro `PMV_INDICES`:

| Campo de `PmvIndex` | aPMV | PMV |
|---|---|---|
| `name` (en los nombres EMS) | `aPMV` | `PMV` |
| `parameters` (líneas de `set_zone_input_data_<zona>`) | `adaptive_coefficient_cooling` y `_heating` (variables `adap_coeff_cooling`, `adap_coeff_heating`) | ninguno |
| `coefficient` (el coeficiente de la estación) | `adap_coeff` | ninguno |
| `inverse` (la consigna PMV del termostato) | `sp/(1-adap_coeff*sp)` | `sp` |
| `monitor` (el índice de la zona) | `aPMV = PMV/(1+adap_coeff*PMV)` | ninguno: el índice es el sensor `PMV_<zona>` |

El esqueleto de los programas es el mismo para todos los índices: `set_zone_input_data_<zona>`, `apply_<name>_<zona>`,
`average_PMV_<zona>` (zonas con varias instancias de ocupantes), `monitor_<name>_<zona>` y
`count_<name>_comfort_hours_<zona>`. El Erl de un índice nuevo se reduce al coeficiente de cada estación, la inversa y
el monitor.

- `apply_apmv_setpoints` conserva la firma, los valores por defecto, los nombres de 0.x (`_accepts_legacy_arguments`)
  y la salida: los IDF de `s07` y `s08` del golden master son idénticos.
- `generate_df_from_args` llama a `arguments_table`, la versión genérica, con las mismas columnas y avisos.
- `_resolve_targets` está en `pmv_index`; `apmv` lo importa, y `apmv_setpoints` (el módulo de 0.x) lo sigue
  exportando.
- `_check_other_indices` impide aplicar dos índices a un modelo, porque actuarían sobre las mismas schedules
  (`PMV_H_SP_<zona>` y `PMV_C_SP_<zona>`). Aplicar el mismo índice dos veces sigue dando avisos y no cambia nada, como
  antes.
- Los modificadores del paramétrico (`funcs_for_besos/param_apmv.py`) buscan las líneas de
  `set_zone_input_data_<zona>` por el nombre de su variable (`_set_input_line`), porque su posición depende del índice:
  antes escribían las líneas 1 a 4, que en un modelo con consignas PMV son otras. `_get_apmv_program_targets` ya no se
  usaba y se ha quitado. `change_adaptive_coeff` (de `apmv`) sigue escribiendo las líneas 1 y 2: solo vale para el
  aPMV, como su nombre dice.

**Lo que se vio al probarlo.**

- El índice de cada zona y las horas dentro de las consignas se calculan en `BeginTimestepBeforePredictor`, con el PMV
  del paso de tiempo anterior: el sensor todavía no tiene el del paso en curso. Ya era así en 1.1.0; ahora lo dice la
  sección 4.8 y lo comprueba `test_pmv_index.py`.
- Con los termostatos de confort térmico (Fanger), los dos backends dan las mismas consignas y variables EMS, pero los
  resultados de EnergyPlus difieren por redondeo: 2.9e-10 °C en la temperatura de las zonas y 7e-4 J en la energía en
  tres días. Ya pasaba en 1.1.0 con el aPMV (comprobado con un worktree de `master`: la misma diferencia máxima que en
  la rama); con los modelos de `AddAccis`, los CSV son idénticos. La sección 4.9 lo dice. Después (2026-11-09) se
  localizó dónde empieza, con las consignas PMV en el modelo de dos zonas y las salidas de los días de calentamiento
  (`Output:Diagnostics` con `ReportDuringWarmup`): el dimensionado es idéntico (el `.eio` solo difiere en la
  convergencia del calentamiento), y la primera diferencia aparece el primer día de calentamiento del periodo (1 de
  julio, de 7:20 a 7:30) en las temperaturas del aire de las dos zonas (en el decimocuarto decimal) y en la potencia de
  refrigeración de la zona 1 (en el undécimo), mientras que en ese paso son idénticas las consignas PMV y las variables
  EMS, las consignas de temperatura que calcula el termostato de confort, la temperatura radiante media, la humedad y
  el PMV. Nace, pues, en la simulación de la climatización o del balance del aire de las zonas, no en el EMS, el PMV ni
  el termostato; más dentro de EnergyPlus no se ha buscado.

## 3. El ePMV (A1)

**El índice.** `PMV_INDICES['epmv']` en `pmv_index.py`, con el mismo esqueleto que los otros índices:

| Campo de `PmvIndex` | ePMV |
|---|---|
| `name` | `ePMV` |
| `parameters` | `expectancy_factor` (variable `expectancy_factor_<zona>`; 0.8 por defecto, también para las zonas que faltan) |
| `coefficient` | `e`: `expectancy_factor_<zona>` en la estación de refrigeración y 1 en la de calefacción |
| `inverse` | `sp/e` para la consigna de refrigeración; la de calefacción, sin cambios salvo con `apply_to_heating` |
| `monitor` | `ePMV = e*PMV` si `PMV > 0`, y `PMV` si no; con `apply_to_heating`, siempre `e*PMV` |
| `options` | `apply_to_heating` y `metabolic_correction` (`False`) |
| `validate` | `0.5 <= e <= 1` en cada valor y en `default_expectancy_factor`; las opciones, booleanas; aviso con `apply_to_heating` |
| `add_objects` | la corrección del metabolismo (abajo) |

El monitor y la inversa son coherentes: el índice que se mide es el que controla el termostato. Si el monitor
multiplicara también los PMV negativos sin que `e` dividiera la consigna de calefacción, el contador de horas tomaría
como confortable un PMV de -0.71 con `e = 0.7` mientras el termostato mantiene -0.5. Así lo decidió el autor (la e solo
en la estación de refrigeración y en la consigna de refrigeración, como Fanger y Toftum, Tabla 3: "solo se ve afectado
el límite superior").

**`add_objects`, el campo nuevo de `PmvIndex`.** Una función que añade los objetos EMS propios del índice y devuelve
sus programas; el motor la llama después de `_add_programs`, de modo que sus programas van al final (tras los de todas
las zonas, con el PMV de cada una ya calculado, también el medio de las zonas con varias instancias) y reciben gestor de
llamadas, y antes de `_add_outputs`, que añade las `Output:Variable` de todas las salidas EMS.

**La corrección del metabolismo** (`_add_metabolic_correction`), por objeto `People` (o `People:Instance`):

- La schedule de actividad del `People` pasa a ser una copia de la suya (`ePMV_Activity_<people>`, del mismo tipo:
  `Schedule:Compact`, `:Constant`, `:Year` o `:File`), que actúa el EMS; un sensor (`Activity_base_<people>`, `Schedule
  Value`) lee la original, que queda como actividad sin corregir. Hace falta una schedule propia por `People` porque la
  original puede ser compartida, y una copia porque EnergyPlus calcula las ganancias del primer paso de cada entorno
  antes de que actúe el EMS: con la copia, ese paso tiene la actividad sin corregir, no un valor arbitrario.
- El programa `correct_activity_<people>`: en la estación de refrigeración, el PMV de su zona (o, si el `People` es de
  varias zonas, el PMV medio de sus ocupantes, ponderado por su número; la media simple si no hay ocupantes), acotado
  entre 0 y 3; en la de calefacción, 0. `metabolic_factor = 1-0.067*PMV`, y la actividad es la base por el factor.
- Salidas `Metabolic Correction Factor_<people>` y `Corrected Activity Level_<people>`; esta informa del actuador, lo que
  EnergyPlus admite y el backend de la API ya resolvía (declara una variable global para los actuadores que se
  informan).
- `set_pmv_input_parameters(activity_level=...)` para un `People` con la corrección lanza `ValueError` antes de cambiar
  nada: la schedule nueva quitaría la corrección. Se comprueba solo para los `People` que recibirían un valor.

**Lo que se vio al probarlo** (EnergyPlus 25.1, tres días de julio y el año del modelo residencial):

- Los sensores leen al principio de cada paso el PMV del paso anterior y los ocupantes del paso actual (EnergyPlus
  actualiza el número de ocupantes con las ganancias internas, antes de `BeginTimestepBeforePredictor`).
- Las ganancias de los ocupantes (`People Total Heating Rate`) son exactamente ocupantes × actividad corregida del paso
  anterior: EnergyPlus calcula las ganancias internas antes de ese punto de llamada. El termostato (en el predictor) y el
  PMV del final del paso sí usan la actividad del paso. Se consideró hacerlo en
  `BeginZoneTimestepBeforeInitHeatBalance`, antes de las ganancias, y se dejó en el mismo punto que el resto, porque la
  estación y el PMV medio de las zonas con varias instancias llegarían con un paso de retraso. Se probó después
  (2026-11-09), cambiando el punto de llamada de los programas `correct_activity_<people>` (fuera del repositorio): las
  ganancias son entonces exactamente ocupantes × actividad corregida del mismo paso, con el mismo PMV (el del paso
  anterior), y el backend de la API admite ese punto (con diferencias de redondeo como las de la sección 2); pero la
  estación llega con un paso de retraso: el primer paso del 1 de octubre aún tiene la corrección (factor 0,9586) con
  e = 1. Las zonas de varias instancias no se probaron. En un año del modelo residencial del cuaderno, la diferencia es
  despreciable: 9149,74 frente a 9149,70 kWh de climatización, el mismo PMV medio (0,539) y la misma temperatura
  operativa media (26,15 °C). Se mantiene `BeginTimestepBeforePredictor`.
- Las acciones sobre `Schedule:Year` funcionan (modelo residencial) y los dos backends dan lo mismo: idéntico en el
  modelo residencial; en el de dos zonas con VRF, las variables EMS y las schedules idénticas y el resto con diferencias
  de redondeo, como con el aPMV (sección 2).
- La aproximación respecto a Fanger y Toftum, con el PMV del programa normativo de ISO 7730:2025 (anexo D, escrito en
  Python fuera del repositorio; sección 6), la temperatura del aire igual a la radiante media, 0,1 m/s y 50 % de
  humedad relativa: con 1,2 met y 0,5 clo, para un PMV de 1 sin corregir, ellos reducen la actividad un 6,7 % (PMV
  0,905) y la corrección converge a un 6,1 % (PMV 0,914); con 1 met, 5,5 % (PMV 0,823 frente a 0,782). Entre 0,1 y
  0,3 m/s y entre 40 y 70 % de humedad, las reducciones son las mismas y los PMV cambian en ±0,01; los valores que se
  calcularon antes con otro script (0,914 frente a 0,906, y 0,824 frente a 0,783) están entre los de 40 y 50 %.

**El paramétrico.** `params_dicts.epmv_setpoints_params` (`expectancy_factor` y los tres de las consignas) y el tipo de
parámetros `'epmv setpoints'` en `SimulationBase`, que aplica `apply_epmv_setpoints` como `'apmv setpoints'` aplica
`apply_apmv_setpoints`; `get_available_parameters` usa `getattr(self, 'is_epmv_setpoints', False)` para los objetos
guardados con versiones anteriores. `change_expectancy_factor_all_zones` comprueba el rango (0,5 a 1).

**La GUI.** La pestaña 2 se llama *PMV-based setpoints*: un desplegable con el índice (`forms.PMV_INDEX_FUNCTIONS`), y
`update_state` desactiva los campos de los otros índices (`forms.PMV_INDEX_PARAMETERS`), también en la tabla de zonas
(`_ZoneTable.set_state(disabled=...)`, que ya existía para el modo mixto). `forms.apmv_arguments` devuelve `index` y
solo los argumentos del índice (`index_setpoint_fields`); una fila de zona con un parámetro de otro índice es un
`FormError`. Las sesiones de 1.1.0 no tienen `index`: se toma `'apmv'`. La tarea pone las entradas del PMV antes que las
consignas. Un test comprueba que los diccionarios de `forms` coinciden con `PMV_INDICES` y las firmas de las funciones.

**El cuaderno.** `accim/sample_files/jupyter_notebooks/example_epmv_setpoints/using_epmv_setpoints.ipynb`, con copias
del modelo y el EPW del cuaderno del aPMV (1,7 MB más en `accim-samples`), registrado en
`docs/prepare_howto_notebooks.py`. Sigue el estilo del del aPMV (besos para leer y simular). Se escribió sin ejecutarlo,
a petición del autor; después se ejecutó (unos 45 s con EnergyPlus 25.1: tres simulaciones anuales) y se exportó: su
página está en el `toctree` de las How-to Guides, en la tabla de `2_installation.md` y en la de `docs/README.md`
§7.1, y la enlazan la sección 4.8.1 y el Quick tutorial. Sus resultados confirman la conclusión: con el ePMV, la
temperatura operativa media de la estación de refrigeración sube de 25,11 a 25,71 °C y la electricidad de la
climatización baja de 10212 a 9588 kWh; con la corrección del metabolismo (un 3,6 % menos de actividad de media), 26,15
°C y 9150 kWh, con el mismo PMV medio (0,54). Las temperaturas no salen en el cuaderno: se comprobaron repitiendo sus
simulaciones aparte.

## 4. La actividad y la vestimenta por estación, y el modelo dinámico de vestimenta de ASHRAE 55 (A5)

**Antes.** `set_pmv_input_parameters` escribía, para cada parámetro de cada `People`, una `Schedule:Compact` constante
(`Sch_Act_<people>`, `Sch_Clo_<people>`, `Sch_Vel_<people>` y `Sch_Eff_<people>`), con un valor para todo el modelo o
uno por zona. Si la schedule ya existía, la volvía a usar con su valor: una segunda llamada con otro valor no cambiaba
nada.

**Ahora.**

- `activity_level` y `clothing_insulation` admiten también un diccionario por estación,
  `{'heating_season': x, 'cooling_season': y}`, para todo el modelo o como valor de una zona en el diccionario por
  zonas. Un diccionario cuyas claves son de las dos estaciones es por estación (tiene que tener las dos, con números:
  si no, `ValueError`); cualquier otro es por zonas, como antes. `air_velocity` y `work_efficiency` no cambian.
- La schedule por estación (`_seasonal_schedule_fields`) tiene el valor de refrigeración desde `cooling_season_start`
  hasta el día anterior a `cooling_season_end`, como el programa `set_cooling_season` (`COOLING_SEASON_LINES`):
  `Through: 4/30`, `Through: 9/30` y `Through: 12/31` con los días por defecto (121 y 274); si la estación pasa de un
  año al siguiente (inicio mayor que fin), al revés. Los días se convierten en fechas con un año no bisiesto, como
  `transform_ddmm_to_int`. `cooling_season_start` y `cooling_season_end` son argumentos solo por nombre, después de
  `verbose`, para no cambiar el significado de las llamadas posicionales; `_day_of_year` los comprueba siempre (un día
  de 1 a 366 o 'dd/mm', y distintos).
- `clothing_insulation='dynamic_ashrae55'` (con mayúsculas o minúsculas) pone `DynamicClothingModelASHRAE55` en el
  campo `Clothing Insulation Calculation Method` del `People` (o del `People:Instance` de EnergyPlus 26.2, que tiene ese
  campo: comprobado en el IDD de la etiqueta `v26.2.0` de EnergyPlus; en las versiones anteriores, en los IDD de 9.4,
  9.6, 25.1 y 25.2) y no toca su schedule de vestimenta, que EnergyPlus no lee con ese método. Un número o un
  diccionario por estación vuelve a poner `ClothingInsulationSchedule` si el campo tenía otro método; con el campo
  vacío o con `ClothingInsulationSchedule`, no lo toca, así que los modelos de antes no cambian.
- Cada llamada escribe de nuevo las schedules de los parámetros que recibe (`_write_compact_schedule`: borra la del
  mismo nombre y crea la nueva, al final de los `Schedule:Compact`). Es la corrección del fallo de antes.
- La corrección del metabolismo copia la schedule de actividad tal como está, también la estacional.
- `accim.sim.people.set_clothing_method(building, method, schedule=None, calculation_method_schedule=None)`, de la
  propuesta, cuyo `schedule` no definía: el autor eligió (2026-11-09, la opción (b) de `notes/questions.md`) que
  `schedule` sea la schedule de vestimenta (la de `ClothingInsulationSchedule`, y la de los periodos del método 1 de
  `CalculationMethodSchedule`) y que `CalculationMethodSchedule` tenga otro argumento, que se llama como su campo del
  IDD, `calculation_method_schedule` (obligatorio con ese método y solo con él). Pone el método en todos los `People`
  (o `People:Instance`); antes de cambiar nada comprueba el método (`CLOTHING_METHODS`, con mayúsculas o
  minúsculas), que las schedules estén en el modelo y que la del método tenga los valores 1 y 2 (`schedule_values` de
  `accim.sim.hvac.schedules`, si puede leerla), y avisa de los `People` sin schedule de vestimenta con los métodos que
  la leen. Con `DynamicClothingModelASHRAE55`, `schedule` es un error, porque EnergyPlus no la lee.
- De la propuesta no se ha hecho `clothing_insulation` como función de la temperatura exterior (necesita E1, o un Erl
  por tramos): `TODO.md`.

**Lo que se vio al probarlo** (EnergyPlus 25.1, el modelo de ejemplo de dos zonas en Sevilla).

- EnergyPlus aplica la schedule por estación en hora local, con el horario de verano del modelo (del último domingo de
  marzo al último domingo de octubre): en la hora estándar de los resultados cambia a las 23:00 del día anterior,
  mientras que el programa EMS de la estación, con `DayOfYear`, cambia a las 0:00. Cambian el mismo día; la diferencia
  es esa hora.
- Con el EPW de Sevilla, sin años bisiestos, una simulación de 2004 no tiene el 29 de febrero: el EMS cambia de estación
  el 1 de mayo, como la schedule.
- El modelo dinámico: EnergyPlus calcula la vestimenta de cada día con la temperatura exterior del primer paso de
  tiempo después de las 6:00 (de 6:00 a 6:10, con seis pasos por hora) y las ecuaciones de ASHRAE 55 de la propuesta
  (Schiavon y Lee, 2013; comprobadas en el artículo y en la norma, sección 6), y la mantiene hasta ese paso del día siguiente; antes del primero de cada periodo de
  simulación, 0,75 clo. Comprobado en tres de los cuatro tramos (de −5 a 5 °C, de 5 a 26 °C y desde 26 °C; en los días
  simulados de Sevilla no hubo menos de −5 °C).
- La salida `Zone Thermal Comfort Clothing Value` solo da la vestimenta con el modelo dinámico: con la schedule, da 0.
  Con `CalculationMethodSchedule` sí da la de la schedule en los periodos del método 1 (1 clo en enero, en la prueba),
  y la del modelo dinámico en los del método 2 (julio).

## 5. Pruebas

- `tests/core/test_pmv_index.py` (A2): el registro y los parámetros de los índices; `apply_apmv_setpoints` escribe el
  mismo modelo que el motor; los objetos EMS de las consignas PMV; las consignas PMV son las del aPMV con coeficientes 0
  (los programas ejecutados con el intérprete Erl de accim, en las dos estaciones, con y sin ocupantes); dos índices en
  un modelo; los modificadores del paramétrico; y tres días de julio con los dos backends de EnergyPlus 25.1.
- `tests/core/test_epmv.py` (A1, 17 pruebas): la comprobación de los argumentos y el aviso de `apply_to_heating`; los
  objetos EMS; las consignas, el ePMV y las horas con el intérprete Erl (las dos estaciones, `apply_to_heating`, sin
  ocupantes); con `e = 1`, las consignas del PMV; la corrección del metabolismo (los objetos, los valores con el
  intérprete, aplicarla dos veces) y la de un `People` de dos zonas (el modelo residencial, `Schedule:Year`);
  `set_pmv_input_parameters` antes y después; el modificador del paramétrico del factor de expectativa; y tres días de
  julio con los dos backends: ePMV = 0,7 × PMV del paso anterior, el factor, la consigna de 0,4/0,7 y las ganancias con
  la actividad del paso anterior.
- `tests/parametric_and_optimisation/test_epmv_parameters.py`: el tipo de parámetros `'epmv setpoints'`;
  `test_legacy_names.py` deja fuera los parámetros posteriores a 1.0.0, que no tienen nombre de 0.x.
- `tests/core/test_gui.py`: los argumentos del ePMV y del PMV, los errores, la coherencia con `PMV_INDICES`, la tarea
  (también con el modelo de ejemplo y la corrección) y los campos que la pestaña activa con cada índice.
- `tests/core/test_pmv_input_parameters.py` (A5, 33 pruebas): los campos de los `People` y los valores de las schedules
  los días 120, 121, 273, 274 y 275; la estación que pasa de un año a otro y la que empieza el 1 de enero o acaba el 31
  de diciembre; el modelo dinámico y la vuelta a la schedule; las llamadas repetidas; los valores por zona; los errores,
  sin cambiar el modelo; un `People` de dos zonas (el modelo residencial); la copia de la corrección del metabolismo;
  `set_clothing_method` (cada método, sus schedules, los errores sin cambiar el modelo y el aviso); y tres simulaciones
  con EnergyPlus 25.1: los valores de las schedules a mediodía de esos días, con el factor de expectativa del ePMV como
  estación de las consignas; la vestimenta del modelo dinámico frente a las ecuaciones de ASHRAE 55 en tres días de
  enero y tres de julio; y `CalculationMethodSchedule`, con la schedule de vestimenta en enero y el modelo dinámico en
  julio.
- `tests/core/test_people_instance.py`: los valores por estación, el modelo dinámico y `set_clothing_method` en los
  `People:Instance` de EnergyPlus 26.2 (con el IDF simulado del archivo, que ahora tiene los campos del método de la
  vestimenta).
- `tests/core/test_energyplus_versions.py`: una prueba nueva con EnergyPlus 26.2, el modelo de ejemplo con `People` y
  con `People:Definition` y `People:Instance`, con la vestimenta dinámica en una zona y la actividad y la vestimenta por
  estación: los `People:Instance` tienen los campos de A5, EnergyPlus simula los dos modelos igual, y la vestimenta
  dinámica es la misma en todas las horas que comprueba (de 8:00 a 24:00).
- El golden master (`s07` y `s08`) comprueba que los IDF del aPMV no cambian.
- `tests/core/test_table_pmv_index.py` (D2, 28 pruebas): CSV con los nombres de columna de EnergyPlus (los de la
  simulación de la sección 7) y valores inventados, con el modelo de DesignBuilder, el residencial de OpenStudio (zonas
  con el nombre de su espacio y un `People` de dos zonas) y uno con dos `People` en una zona: los nombres de las salidas
  de los tres índices y de la corrección del metabolismo; que ningún nombre de una zona, de un bloque o del edificio
  contenga otro; la media en el tiempo y la suma de las horas; la actividad corregida sin convertir; los valores de
  bloque y de edificio, también con una zona excluida; `rename_cols=False`; `standard_outputs`;
  `format_table('comfort hours')`; los nombres `<IDF>[<EPW>.csv`, junto a los de `AddAccis` en la misma tabla, y el
  error con otros; `time_plot` del ePMV y sus consignas (una columna por nombre); y `wrangled_table` de dos modelos en
  dos ciudades. Una prueba exige un nombre en `Table` para cada salida de `zone_outputs` (o que mantenga el suyo a
  propósito).
- El golden master y las pruebas de EnergyPlus 26.1 y 26.2 se ejecutaron (2026-11-09) en un ordenador sin esas
  versiones, con los zip de NREL extraídos fuera del repositorio y enlazados (uniones de directorio) temporalmente en
  `C:\EnergyPlusV26-1-0` y `C:\EnergyPlusV26-2-0`: 87 passed. Con `ACCIM_ENERGYPLUS_DIR` no basta: besos (la
  configuración `s09` del golden master) y cuatro pruebas de `test_energyplus_versions.py` buscan EnergyPlus en su
  carpeta por defecto.

## 6. Lo comprobado en las normas y los artículos

Comprobado en UNE-EN ISO 7730:2025, UNE-EN 16798-1:2020 (EN 16798-1:2019) y UNE-CEN/TR 16798-2:2019, que faltaban
cuando se escribieron las propuestas (§9.2 de la v02), y en los textos de A5:

- Las categorías del PMV que citan la sección 4.8 del uso detallado, el docstring de `apply_pmv_setpoints` y
  `PMV_INDICES['pmv']` (−0,2 y 0,2; −0,5 y 0,5; −0,7 y 0,7) son las categorías I, II y III de la tabla A.1 de ISO
  7730:2025 y de la tabla B.1 de EN 16798-1; las dos tienen además la IV (−1 y 1). ISO 7730:2025 llama I a III a las
  categorías A, B y C de la edición de 2005, así que el cuaderno del ePMV ya no dice «category B of ISO 7730», sino
  «category II of EN 16798-1 and ISO 7730»; se ejecutó y exportó de nuevo, con los mismos resultados.
- La vestimenta del ejemplo de A5 (1 clo en la estación de calefacción y 0,5 en la de refrigeración) es la que suponen
  EN 16798-1 (tabla B.2) e ISO 7730:2025 (A.4) para sus criterios de diseño; ISO 7730 pide estimar la vestimenta
  teniendo en cuenta la estación del año (4.1). El aislamiento «dinámico» de ISO 7730 (C.2, ISO 9920: lo que lo reducen
  el movimiento del cuerpo y el del aire) no es el modelo dinámico de vestimenta de ASHRAE 55 de A5.
- El programa del PMV del anexo D de ISO 7730:2025, escrito en Python fuera del repositorio, reproduce la tabla D.1 con
  diferencias de redondeo de 0,01 en tres de sus trece casos; con él se comprobó la aproximación de la sección 3.
- CEN/TR 16798-2 no interviene en la 1.2.0. Su evaluación del confort a largo plazo, para las propuestas C2 y D1, está
  en su apartado 8 y en su anexo D (informativo); la v02 de las propuestas la cita como anexo F.
- El modelo dinámico de vestimenta de A5, en el artículo original (Schiavon y Lee, 2013, *Building and Environment* 59,
  250-260, que también faltaba) y en ANSI/ASHRAE 55-2020: las ecuaciones de la propuesta, de la documentación y de las
  pruebas son la ecuación 10 del artículo (§3.6) y las de la figura 5-1 de la norma (5.2.2.2 g y su apéndice
  informativo, «Method 4»). La norma lo admite en edificios climatizados mecánicamente y avisa de que, al basarse en
  estudios de campo, puede no valer para todas las culturas y tipos de ocupación (lo dice la sección 4.8 del uso
  detallado); no se aplica a ocupantes con más de 1,5 clo (5.2.2.3). El artículo recuerda que las normas suponen 1 clo
  en invierno y 0,5 en verano, como el ejemplo de A5.

## 7. Las simulaciones de las consignas basadas en el PMV en `Table` (D2)

La propuesta D2 pide que `Table` reconozca `ePMV_<zone>`, `e_<zone>` y `aPMV_<zone>` en el renombrado (`rename_cols`) y
en las figuras de `time_plot`; también `Tout_metric` y `HoursBelow_*`, que son salidas de B1 y B5, que accim no tiene
(quedan en `TODO.md`). El factor de expectativa se llama `Expectancy Factor_<zone>`, no `e_<zone>`. La v03 de las
propuestas (del autor, en git desde `4d5fb90`, escrita sobre el código de la 1.1.0) añade `Activity_corrected_<zone>`
(aquí, `Corrected Activity Level_<people>`, de cada `People`), `ATHB_PMV_<zone>` (A4) y `HoursBelow_*_<zone>` (D1 o
B5), `wrangled_table` y las unidades (adimensional, W/persona, °C, h): todo hecho menos las salidas de A4, B1, B5 y D1,
que accim no tenía entonces (hechas al final, sección 22).

**Antes** (comprobado el 2026-11-09 con tres días de julio del modelo de ejemplo con las consignas del ePMV y la
corrección del metabolismo, EnergyPlus 25.1, con un script fuera del repositorio):

- `Table` partía el nombre de cada CSV por `[` en las doce columnas de los nombres de los IDF de `AddAccis` (`Model`,
  `ComfStand`... `EPW`). Los IDF de las consignas del PMV no son de `AddAccis` (la GUI los llama
  `<entrada>_<índice>.idf`), así que `run_ep` llama a sus CSV `<IDF>[<EPW>.csv`, con dos partes, y `Table` se paraba
  con `ValueError: Columns must be same length as key`; también desde la pestaña de la GUI, que pasa a `Table` todos
  los CSV con `[`.
- Con un nombre de doce partes, las salidas EMS de las zonas quedaban con su nombre EMS en mayúsculas
  (`EMS:EPMV_BLOCK1:ZONE1 [](HOURLY)`), sin valores de bloque ni de edificio, y `standard_outputs=True` las quitaba.
- Al agregar en el tiempo, `Table` solo promedia las salidas de `_AVERAGED_OUTPUTS`; a las demás les aplica
  `frequency_agg_func`. Con `'sum'` y valores diarios, sumaba el índice (15,33 en vez de 0,639), el factor de
  expectativa (16,8 en vez de 0,7), las consignas, las schedules de los termostatos y la temperatura del aire, que solo
  añaden estas consignas; el PMV de EnergyPlus sí se promediaba.
- `Corrected Activity Level` (W por persona) pasaba de `[W]` a `(Wh)` y luego a kWh/m2, como si fuera una energía.
- Con `normalised_energy_units=True` (por defecto), los totales de bloque y de edificio de la energía se dividen por
  la suma de las superficies de las zonas (las salidas EMS `Zone Floor Area` del ACCIS); estas simulaciones no las
  tienen, así que la suma era 0 y los totales, infinitos (en la simulación del modelo residencial, con su VRF, el total
  de refrigeración del edificio). Pasaba lo mismo con `output_type='simplified'`, que tampoco añade esas salidas.

**Ahora.**

- `_name_fields` (en `main.py`) da las doce columnas de cada nombre: las partes, si son doce; si son dos
  (`<IDF>[<EPW>.csv`), el IDF en `Model`, el EPW en `EPW` y `CS_X`, `CA_X`... `NS_X` en las demás, como los argumentos
  de `AddAccis` que no se aplican; con otro número de partes, un `ValueError` con el nombre del archivo y los dos
  patrones (antes, el error de pandas de arriba).
- Los nombres de las salidas salen del motor, para que no se separen: `accim.sim.pmv_index` tiene
  `zone_outputs(pmv_index)` (las salidas de cada zona que `_add_outputs` escribía en un diccionario dentro de la
  función; ahora las escribe de ahí, en el mismo orden: el golden master no cambia), `PMV_SETPOINT_SCHEDULES`
  (`PMV_H_SP`, `PMV_C_SP`) y `METABOLIC_CORRECTION_OUTPUTS`.
- El módulo nuevo `accim/data/postprocessing/pmv_index_columns.py` dice qué hace `Table` con ellas, sin engordar el
  constructor (lo que pide R-04): `averaged_outputs()` (todas menos los contadores de horas, que se suman), que
  `_averaged_outputs()` de `main.py` añade a `_AVERAGED_OUTPUTS` en la agregación en el tiempo y al juntar las
  instancias de una zona; `standard_outputs()`, que se añade a la lista de `standard_outputs=True`; `power_outputs()`,
  que no se convierten en energía (la actividad corregida); `comfort_hours()`, para
  `format_table(type_of_table='comfort hours')`; y `zone_columns()`, las columnas de las zonas con su zona y su nombre
  en `Table`.
- `zone_columns` reconoce `EMS:<salida>_<zona>...` con la salida exacta (sin la exactitud,
  `EMS:COMFORTABLE HOURS_NO APPLICABILITY_<zona>`, del ACCIS, sería `Comfortable Hours`): el resto del nombre tiene que
  empezar por la zona que `zone_of` encuentra en la columna. En las zonas que se llaman como su espacio, detrás de la
  zona va el nombre del `People` (`Floor_1_Residential_Living_Occupants`), como en las salidas del ACCIS. Las schedules
  de los termostatos, `PMV_H_SP_<zona>:SCHEDULE VALUE`, con la zona exacta.
- Los nombres en `Table` (sección 4.7.3 del uso detallado): el índice y su coeficiente, con su nombre
  (`Block1:Zone1_aPMV`, `Block1:Zone1_Expectancy Factor`); las consignas, con el índice entre paréntesis, como las
  unidades de las temperaturas de consigna (`Block1:Zone1_Heating Setpoint (aPMV)`,
  `Block1:Zone1_Cooling Setpoint_No Tolerance (aPMV)`); los contadores, con `(h)`; las schedules,
  `Thermostat Heating Setpoint (PMV)` y `Thermostat Cooling Setpoint (PMV)`; la temperatura del aire, como la operativa.
  Las figuras de `Table` toman las columnas cuyo nombre contiene el que se les da, así que ningún nombre puede contener
  otro: con `Block1:Zone1_aPMV Heating Setpoint`, pedir `Block1:Zone1_aPMV` daría también las consignas. Por eso las
  consignas llevan el índice detrás.
- Mantienen su nombre EMS: `PMV_<zona>` de las consignas del PMV (`Block1:Zone1_PMV` ya es el PMV de EnergyPlus; el
  del EMS es el del paso anterior, la media de los ocupantes ponderada por su número), `Occupied hours_<zona>` (es la
  misma columna que `Occupied Hours_<zona>` del ACCIS, que `Table` no renombra; cambiarla cambiaría las tablas del
  ACCIS) y las salidas de la corrección del metabolismo de los `People` de varias zonas.
- Las salidas de la corrección del metabolismo son de cada `People` (`EMS:<salida>_<People>`): `_occupied_zones` da a
  las de un `People` de una sola zona (target) el sufijo EMS de la zona (`metabolic_correction_suffixes`), así que se
  llaman como la zona (`Block1:Zone1_Corrected Activity Level (W/person)`) y, en una zona con varios `People`, se
  promedian, como las salidas de las instancias de una zona (`_rename_and_merge_columns`). No tienen valores de bloque
  ni de edificio.
- Los nombres nuevos no tienen `[`, que `wrangled_table` usa para separar el nombre de la columna del de la simulación,
  y ninguno contiene otro, así que `wrangled_table` toma una columna por nombre, como las figuras.
- `_add_pmv_index_levels` (en `main.py`) añade los valores de bloque y de edificio (suma y media, con `level`,
  `level_agg_func` y las zonas excluidas, como los demás) del índice, el coeficiente, las consignas y los contadores; la
  temperatura del aire, por `outputdict`. Las schedules de los termostatos no los tienen: valen −100 y 100 con la zona
  vacía.
- `_zorder` dibuja encima las series cuyo nombre tiene `Setpoint` (antes, `Setpoint Temperature`), en `time_plot` y en
  `scatter_plot`.
- `per_area` (en el paso de la normalización del constructor) divide los totales de bloque y de edificio por su
  superficie solo donde es positiva, y deja NaN en las demás filas, que lista con un mensaje, como ya listaba la
  energía de las zonas que no puede dividir. En una tabla mixta, la energía de las zonas ya era NaN en las filas sin
  superficie (división por NaN).
- `_add_pmv_index_levels` añade las columnas nuevas de una vez (`pd.concat`): una a una, pandas avisaba de que la tabla
  quedaba fragmentada (`PerformanceWarning`).
- No se ha cambiado: el `PMV` de EnergyPlus se sigue juntando con la media simple de las instancias de una zona,
  mientras que el `PMV_<zona>` del EMS pondera por el número de ocupantes; `ComfStand` deja de ser una variable de la
  tabla si sus valores son un estándar y `CS_X` (la regla de `Table` para los argumentos que no se aplican, `_X`), así
  que en una tabla con simulaciones de los dos tipos se distinguen por `Model`.

## 8. Las consignas del ACCIS sin EnergyPlus (E1)

La propuesta E1 pide `accim/sim/preview.py` con `outdoor_metrics(epw, alpha=0.8, days=30)`,
`compute_setpoints(epw, comfort_standard, category=None, comfort_mode=None, **custom_arguments)` y `plot_setpoints(df)`,
con las convenciones de EnergyPlus (Engineering Reference 25.2, §19.1), y pruebas frente al CSV de una simulación del
IDF de ejemplo para los ComfStand 1, 2 y 99, con la tolerancia del redondeo `SetpointAcc`. El brief del autor añade que
dé también las series exteriores con las que B1 iniciará las medias móviles en Erl (decisión D3), y la decisión D9, que
reproduzca las medias de EnergyPlus y ejecute el Erl de `get_setpoint_ems_code` con `accim.sim.ems.erl`.

**Antes.** `get_setpoint_ems_code` daba el Erl de cada combinación como texto, con los subprogramas recortados a las
líneas del modo de confort: no se puede ejecutar tal cual, porque `SetAST_Master` llama a los subprogramas enteros.
`accim.sim.ems.erl` (`ErlProgramSet`) ya interpretaba el Erl en Python para el backend de la API. No había forma de ver
las consignas de un clima sin simular.

**Ahora.**

- `accim.utils.get_setpoint_ems_programs` (en `ems_code.py`) da los programas de `get_setpoint_ems_code` por nombre y
  en el mismo orden (`SetInputData_<zone>`, `SetAppLimits`, `ApplyCAT`, `SetComfTemp`, `SetAST`, `SetAST_Master`, los
  subprogramas enteros y `SetASTnoTol`), con los mismos argumentos y valores por defecto; exige la categoría y el modo
  de confort cuando el estándar los tiene. Las comprobaciones de los argumentos están en `_checked_arguments`, que
  comparten las dos funciones; la salida de `get_setpoint_ems_code` no cambia.
- `accim.sim.preview` (módulo nuevo):
  - `read_epw_dry_bulb`: la temperatura seca de cada hora del EPW (las 8 líneas de cabecera, y días enteros de las
    horas 1 a 24).
  - `outdoor_metrics`: las temperaturas exteriores de referencia como las definen las normas (v03 §11.4), por hora o
    por día (`frequency`): media, máxima y mínima diarias; `RMOT`, la media móvil de EN 16798-1 (B.1) con cualquier α,
    calculada para un año que se repite (la suma infinita es la de los días del año dividida por 1 − α^n); `RMOT_7day`
    (B.2); `PMOT_n`, la media de los `days` días anteriores (ASHRAE 55-2020, 5.4.2.1); `Te_ref_nl` (van der Linden et
    al., 2006, con la media de la máxima y la mínima de cada día); y la media mensual. Los primeros días toman los
    últimos del archivo. Es la serie diaria con la que B1 iniciará las medias en Erl (D3).
  - `energyplus_running_means`: las medias que el EMS lee de EnergyPlus (`RMOT`, CEN 15251; `PMOT`, ASHRAE 55), tal
    como las calcula EnergyPlus 25.1, comprobado con simulaciones y con su código (`ThermalComfort.cc`):
    - `PMOT`: la media simple de las medias de los 30 días anteriores (ec. 19.70). Los días anteriores al periodo de
      simulación son los del EPW (media de sus 24 valores; para los primeros días del año, los últimos del archivo).
    - `RMOT`: el primer día del periodo, la suma ponderada de los 7 días anteriores de la ec. 19.82, que EnergyPlus no
      divide por 1 − α⁷ (con α = 0,8), así que sale baja los primeros días (en Sevilla, 5,92 °C el 1 de enero frente a
      8,34 °C de la B.1; 0,5 °C menos una semana después); el primer día no se actualiza; después, la ec. 19.83 con la
      media del día anterior.
    - La media de un día simulado es la de la temperatura exterior del primer paso de cada hora, que EnergyPlus
      interpola entre el valor horario anterior y el actual: media del EPW + ((N − 1)/N)·(T(d − 1, 24 h) − T(d, 24 h))/24,
      con N pasos por hora. El primer día del periodo, la hora anterior a la primera es la última del mismo día (el
      calentamiento repite el día), así que su media es la del EPW.
    - Con un `.stat` junto al EPW, EnergyPlus toma `PMOT` de sus medias mensuales; no se reproduce (documentado y en
      `TODO.md`). Hace falta un EPW de 365 días.
  - `compute_setpoints`: ejecuta con `ErlProgramSet` los programas, en el orden de `RunACCIS_<zone>`
    (`SetInputData_Z`, `SetAppLimits`, `ApplyCAT`, `SetComfTemp`, `SetAST`, que llama a `SetAST_Master` y a los
    subprogramas, `SetASTnoTol`, y `CountHours_Z` con `Z_OpT = 0`, para la aplicabilidad), en cada paso de tiempo, desde
    `start_date` hasta el final del año. El estado inicial es el de `InitASTvariables` (`ACST`, `AHST` y `ComfTemp`
    nulos, `CoolingSeason = 0`) y `ZoneTimeStep = 1/N`. Los sensores del EMS se leen en
    `BeginTimestepBeforePredictor`: en el primer paso de cada día leen la media del día anterior (y 0 en el primer paso
    del periodo), y `CurrentTime` es el final del paso (comprobado con el ComfStand 0: el paso que acaba a las 8:00 ya
    tiene las consignas del día). Los programas solo se ejecutan cuando cambian sus entradas (`RMOT`, `PMOT`, el día y,
    si lo usan, `CurrentTime`): con las mismas entradas dan lo mismo. Los valores horarios son la media de los pasos,
    como las salidas EMS de EnergyPlus (`Averaged`); `applicable` y `cooling_season`, los del último paso de la hora.
    Un valor nulo (la temperatura de confort de las consignas fijas) sale NaN; EnergyPlus lo informa como 0.
    `Tout_metric` es la media móvil que usan las líneas de las consignas del modo de confort (o `SetComfTemp`).
    Un año con 6 pasos por hora tarda menos de un segundo.
  - `plot_setpoints`: las consignas, la temperatura de confort y la media móvil del estándar.
- Pruebas: `tests/core/test_preview.py`, 30 pruebas: las fórmulas con EPW inventados; las medias de EnergyPlus
  (arranque, días simulados, inicio del año); los programas frente al texto de `get_setpoint_ems_code`; los argumentos;
  y dos simulaciones del modelo de ejemplo con EnergyPlus 25.1 (EN 16798-1 en una zona y ASHRAE 55 en la otra, 36 días
  de enero y febrero, horario; el modelo CUSTOM y ESP CTE, 4 días de julio, por paso de tiempo), con tolerancia
  0,0001 °C en las consignas y 1e-9 en las medias. Antes, cinco experimentos fuera del repositorio (ComfStand 1 un año
  horario; 2 del 10/03 al 20/04 horario; 1, 0 y 99 unos días por paso) coincidieron a la precisión de la máquina
  (~1e-14).
- Desviación de la v03: dice que, al calcularse del EPW, "no hay transitorio de arranque". EnergyPlus sí lo tiene en la
  media de CEN 15251 (la ec. 19.82 sin normalizar); se reproduce EnergyPlus, como pide D9.
- No cambian los IDF de salida ni la GUI (E1 no añade argumentos a `AddAccis`). Al comprobarlo con EnergyPlus salieron
  dos posibles errores de los ComfStand 9 y 10 (las medias de 7DRM y 30DRM parecen cambiadas, y la consigna de
  calefacción del modo 1 del 9 fuera de los límites lleva el signo de la de refrigeración): están en `TODO.md`,
  pendientes del autor, sin tocar.

## 9. La verificación de lo que calcula el EMS (E2)

La propuesta E2 pide a `verify_accim_simulation` (`accim/utils/verification.py`) que compruebe `ePMV = e·PMV`,
`aPMV = PMV/(1 + λ·PMV)`, `Activity_corrected = met·(1 − 0.067·PMV_prev)` con `PMV_prev > 0`, `Tout_metric` frente a
`outdoor_metrics()` (B1), `AHST ≥ AHSTfloor` y `ACST ≤ ACSTceil` (B5) y, para B3, que las consignas de los modelos
registrados coinciden con `compute_setpoints`. El brief añade: `ePMV = e·PMV` solo con PMV > 0 (así está hecho) y la
corrección del metabolismo «con la tolerancia del 5,5–6,1 %».

**Antes.** `verify_accim_simulation` tenía dos comprobaciones de los IDF de `AddAccis`: la temperatura operativa
dentro de las consignas mientras se climatiza (1) y las condiciones de las ventanas en modo mixto (2). En un IDF con
consignas basadas en el PMV no encontraba zonas (busca los sensores `<zona>_OpT` del ACCIS) y daba todo por bueno.

**Lo que hace el EMS** (comprobado el 2026-11-09 con tres simulaciones de EnergyPlus 25.1 con salidas por paso de
tiempo, del 28/04 al 03/05: aPMV y PMV en el modelo de ejemplo, ePMV con la corrección en el residencial, cuyo
`People` es de dos plantas): en `BeginTimestepBeforePredictor`, el sensor del PMV de cada `People` lee el del paso
anterior y el de sus ocupantes, el del paso actual (`Occupied hours_<zona>` y la schedule de 100 siguen a los
ocupantes del paso, no a los del anterior). Con eso, las salidas cumplen las fórmulas con diferencias de 1e-16, salvo
el primer paso de cada entorno (los días de diseño y el periodo de simulación), cuyo PMV anterior es el del
calentamiento.

**Ahora.**

- Comprobación 3 (`_pmv_index_mismatches`), en los modelos con programas `apply_<índice>_<zona>` de
  `accim.sim.pmv_index`, con las salidas por paso de tiempo (con las horarias no se hace y avisa: la media horaria no
  cumple las fórmulas, por el paso de retraso y porque la media de una función no es la función de la media):
  - El PMV de la zona que lee el EMS: el del `People` de la zona en el paso anterior; con varios `People`
    (`PMV_<zona>_<n>`), su media ponderada por sus ocupantes del paso (la media simple si no hay), como
    `average_PMV_<zona>`. Los sensores dicen de qué salidas se leen.
  - `Check3_aPMV`: aPMV = PMV/(1 + λ·PMV), con λ de la salida `Adaptive Coefficient_<zona>`.
  - `Check3_ePMV`: ePMV = e·PMV si PMV > 0 y PMV si no, con e de `Expectancy Factor_<zona>`; si el programa
    `monitor_ePMV_<zona>` no tiene `if` (`apply_to_heating=True`), e·PMV siempre.
  - `Check3_PMV`: el PMV de las consignas del PMV es el del paso anterior.
  - `Check3_MetabolicFactor`: el factor de cada `People` es 1 − 0,067·PMV (entre 0 y 3) en la estación de
    refrigeración y 1 en la de calefacción; la estación sale de los programas `set_cooling_season_input_data` y
    `set_cooling_season` del modelo, ejecutados con el intérprete de Erl de accim para cada día. Con un `People` de
    varias zonas, la media de sus PMV ponderada por los ocupantes (`resolve_targets` da las zonas de cada `People`).
  - `Check3_CorrectedActivity`: la actividad corregida es la actividad sin corregir por ese factor; solo si las
    salidas tienen la actividad sin corregir (`Schedule Value` de la schedule del sensor `Activity_base_<people>`).
  - La tolerancia del 5,5–6,1 % del brief: es la reducción de la actividad para un PMV de 1 *antes* de la corrección,
    cuando la corrección converge, y las salidas no tienen ese PMV. Se comprueba la relación exacta del EMS (con el PMV
    del paso anterior); queda en `notes/questions.md`, decidido provisionalmente.
- Comprobación 4 (`_setpoint_mismatches`), solo con el argumento nuevo `epw`, en los IDF de `AddAccis`: las salidas
  de cada zona (`Comfort Temperature_<zona>`, `Adaptive Cooling Setpoint Temperature_<zona>`... con y sin tolerancia)
  frente a `compute_setpoints` con los argumentos de su programa `SetInputData_<zona>`
  (`_compute_setpoints_arguments`, por `INPUT_VARIABLES`; la tolerancia es `AHSTtol`, y `ACSTtol` debe ser su
  opuesta), el EPW, el primer día del `RunPeriod` y los pasos por hora del objeto `Timestep` (6, el valor por defecto
  de su campo en el IDD, si está vacío; si no hay objeto, los de las salidas por paso); y las medias móviles de
  EnergyPlus frente a `energyplus_running_means`. Usa las salidas por paso de tiempo o, si no, las horarias, del
  último entorno (el periodo de simulación); si este no empieza el primer día del `RunPeriod`, no compara. Cubre todos
  los ComfStand, así que los de B3 pasarán por ella. `accim.sim.preview.SETPOINT_EMS_VARIABLES` da la variable EMS de
  cada columna de `compute_setpoints`.
- La hora de cada fila sale de `Date/Time` (`_dates_and_times`: el final del paso, con 24:00:00 como medianoche del
  día siguiente, y la fecha de la fila, también a las 24:00:00), en el año de `compute_setpoints` (2007, o 2008 con un
  29 de febrero); `_environment_starts` marca la primera fila de cada entorno (la que no sigue a la anterior por un
  paso). `_Outputs` busca las salidas por clave y variable, sin distinguir mayúsculas.
- El argumento `calculation_tolerance` (0,001) es la diferencia admitida en las comprobaciones 3 y 4. Las
  comprobaciones 1 y 2 no cambian. Las descripciones que se imprimen son ASCII (la consola de Windows, cp1252, no
  imprime λ).
- Pruebas: `tests/core/test_verification.py`, 12: las fechas y los entornos; la media ponderada; los argumentos de
  `compute_setpoints`; la comprobación 3 con salidas inventadas (aPMV, ePMV con y sin `apply_to_heating`, PMV; un
  valor erróneo; el aPMV del mismo paso; la corrección de un `People` de dos zonas, que con los ocupantes del paso
  anterior falla; sin salidas por paso, aviso); la comprobación 4 con salidas de `compute_setpoints` tras un día de
  diseño (otro EPW y otro `RunPeriod`); y dos simulaciones de EnergyPlus 25.1 (ePMV con la corrección, sin errores con
  tolerancia 1e-6; el modelo CUSTOM y ESP CTE frente a `compute_setpoints`, sin errores con su EPW y con errores en
  las medias y en el CUSTOM, no en ESP CTE, con otro).
- Encontrado de paso (en `TODO.md`, sin tocar): la comprobación 1 no encuentra las salidas de las zonas cuyo nombre
  tiene `:` (como `Block1:Zone1`), porque parte el nombre de la columna por el primer `:`; las comprobaciones nuevas
  buscan por clave y variable. Quedan para B1 y B5 sus comprobaciones (`Tout_metric`, suelo y techo).

## 10. El catálogo de coeficientes adaptativos del aPMV y su elección por el signo del PMV (A3)

La propuesta A3 pide `APMV_ADAPTIVE_COEFFICIENTS` en `accim/constants.py` (Yao 2009; GB/T 50785-2012 por zona
climática y tipo de edificio; los λN de la Tabla 6 de Zhang, Yao y Li 2024 por zona Köppen, de grado 'literature'),
claves del catálogo en `adaptive_coefficient_cooling/heating` resueltas en `generate_df_from_args`, un aviso con las
entradas 'literature', `get_adaptive_coefficients(key)` y la opción `adaptive_coefficient_by='season'|'pmv_sign'`. La
decisión D4 del brief mantiene `'season'` por defecto y admite las entradas 'literature' con aviso.

**Antes.** `apply_apmv_setpoints` tomaba λ como números (o diccionarios de números por zona), y el programa
`apply_aPMV_<zona>` elegía el de la estación (`adap_coeff_<zona>`), con el que `monitor_aPMV_<zona>` calculaba el aPMV
y con el que se convertían las dos consignas en las consignas PMV de los termostatos.

**Ahora.**

- `accim/constants.py`: `APMV_ADAPTIVE_COEFFICIENTS`, con los valores de la v03 (§11.2 y A3): `cooling` es el λ de las
  sensaciones cálidas (PMV ≥ 0) y `heating` el de las frías (PMV < 0), que `apply_apmv_setpoints` toma como
  `adaptive_coefficient_cooling` y `_heating`; `grade` ('standard' para Yao 2009 y GB/T 50785; 'literature' para los
  14 de Zhang 2024), `source` y `notes`. Aw no tiene λ de sensaciones frías (`None`). La Tabla 6 de Zhang da cada fila
  como «PMV<0 / PMV>0»: en el catálogo, `heating` y `cooling`.
- `accim/sim/pmv_index.py`:
  - `get_adaptive_coefficients(key)` (una copia de la entrada; `ValueError` con las claves válidas) y
    `resolve_adaptive_coefficients(values)`, que sustituye las claves de los cuatro argumentos de λ (también como
    valores de los diccionarios por zona) por el coeficiente de su lado y avisa una vez por clave 'literature' (muchos
    λN saturan en ±0,66 y algunos signos contradicen el mecanismo adaptativo: λ < 0 con PMV > 0 en Cfb, Csc, Dfb y Dwa;
    λ > 0 con PMV < 0 en Af y Cfa). Una clave sin coeficiente para su lado (Aw en calefacción) da `ValueError`.
  - `PmvIndex` tiene dos ganchos nuevos: `resolve` (los valores de los parámetros que se usan, a partir de los dados;
    `_index_values` lo llama antes de `validate`), y `seasonal_coefficient(options)` (si `apply_<índice>_<zona>` elige el
    coeficiente de la estación; si no, lo elige el monitor).
  - El índice 'apmv' tiene la opción `adaptive_coefficient_by` ('season' por defecto, o 'pmv_sign';
    `ADAPTIVE_COEFFICIENT_BY`; `_apmv_validate`). Con 'pmv_sign': `apply_aPMV_<zona>` solo elige las tolerancias por
    estación; `monitor_aPMV_<zona>` elige `adap_coeff_<zona>` por el signo de `PMV_<zona>` (el del paso anterior; el
    monitor va detrás de `average_PMV_<zona>`, así que también en las zonas con varios `People`) antes de calcular el
    aPMV; y la consigna de calefacción se convierte en la consigna PMV del termostato con λ de calefacción, y la de
    refrigeración con λ de refrigeración (`_apmv_inverse`), sea cual sea la estación. Esto último no lo dice la v03: es
    la inversa del aPMV con λ por el signo (una consigna negativa está en el lado frío); con el λ del signo del PMV de
    cada momento, las consignas del termostato cambiarían cada vez que el PMV cambia de signo. Queda en
    `notes/questions.md`, decidido provisionalmente.
  - Con 'season', las líneas no cambian (golden master idéntico).
- `accim/sim/apmv.py`: `apply_apmv_setpoints` acepta claves (los tipos de los argumentos lo dicen) y el argumento nuevo
  `adaptive_coefficient_by` (al final de la firma); `generate_df_from_args` resuelve las claves; `get_adaptive_coefficients`
  se exporta desde aquí, como pide la propuesta. Cada argumento toma el coeficiente de su lado: para usar los dos de una
  entrada hay que dar la clave a los dos (la v03 sugiere que una clave rellene los dos; queda en `notes/questions.md`,
  decidido provisionalmente, porque los valores por defecto son números y no se distingue un valor explícito igual al
  defecto).
- GUI (`accim/gui/forms.py`, `app.py`): en la pestaña *2. PMV-based setpoints*, *λ of the literature* (las claves del
  catálogo) rellena los dos campos de λ (el de calefacción no, si la entrada no tiene) y muestra las notas, la fuente
  y el grado (con 'literature', que hay que comprobarlos), y *Adaptive coefficient by* da `adaptive_coefficient_by`;
  ambos solo con el aPMV. Los campos siguen siendo números. `forms.APMV_OPTIONS` y `forms.ADAPTIVE_COEFFICIENT_BY`
  coinciden con los de `accim.sim.pmv_index` (probado); los rótulos de λ dicen «cooling season or PMV >= 0» y «heating
  season or PMV < 0» (sin «≥», que cp1252 no tiene: `tests/core/test_printed_messages.py`).
- Pruebas: `tests/core/test_apmv_coefficients.py` (6: el catálogo frente a los valores de la v03, incluidos los signos
  anómalos; `get_adaptive_coefficients`; la resolución y el aviso; el IDF con claves igual al de números;
  `generate_df_from_args`; el Erl de 'pmv_sign' con el intérprete en las dos estaciones y con PMV positivo, negativo y
  cero; y una simulación de EnergyPlus 25.1 con los dos backends, CSV iguales, los dos λ usados y la comprobación 3 de
  `verify_accim_simulation` sin errores), y en `tests/core/test_gui.py`, los formularios y la pestaña.
- Comparación de backends (`run_ep(backend='ems')` frente a `run_ep(backend='api')`, el modelo de ejemplo con
  'pmv_sign' y los λ de `gbt50785_cold_general`, del 24/04 al 07/05, salidas por paso y horarias): 2016 filas × 81
  columnas idénticas (diferencia máxima 0,0); 5,0 s frente a 7,4 s.

## 11. La métrica exterior del modelo personalizado (B1)

La propuesta B1 pide el argumento `custom_outdoor_metric` del modelo personalizado (ComfStand 99), `'pmot'` por
defecto (el comportamiento de antes), con `'rmot'`, `'rmot_alpha'` (y `custom_alpha`), `'rmot_7day'`, `'daily_mean'`,
`'ndrm'` (y `custom_days`), `'monthly_mean'` y `'te_ref_nl'`, calculadas en Erl sin
`EnergyManagementSystem:TrendVariable` (el backend de la API no lo admite), con `Tout_metric` como variable global y
salida EMS, y que `SetComfTemp`, `SetAppLimits` y `COUNT_HOURS` la usen con ComfStand 99. Las decisiones D3 (arranque
con los valores del EPW dado a AddAccis, o con PMOT y aviso; `'monthly_mean'` exige el EPW) y D7 (α fuera de 0,6–0,9 y
días fuera de 7–30 avisan) del brief la completan. Las ecuaciones son las de la v03 §11.4: EN 16798-1:2019, anexo B,
fórmulas (B.1) y (B.2); ASHRAE 55-2020, 5.4.2.1; van der Linden et al. (2006).

**Antes.** El modelo personalizado calculaba su temperatura de confort (`PMOT*m+n`), sus consignas
(`SetAST_CS99_0`), las horas (`CountHours_<zona>`) y, en modo mixto, la consigna de ventilación (`SetVST`) con `PMOT`,
la media de ASHRAE 55 de EnergyPlus.

**Ahora.**

- `accim/sim/ems/outdoor_metric.py` (nuevo):
  - `OUTDOOR_METRICS` (nombre → código, el valor de `CustAST_metric`: pmot 0 ... te_ref_nl 7), `metric_code`,
    `metric_name`, `check_outdoor_metric_arguments` (errores y los avisos de D7), `ring_days` (los días que se guardan:
    30, o más si una zona tiene más `custom_days`).
  - Tres programas: `SetOutdoorMetric` (del edificio, en BeginTimestepBeforePredictor antes de los de las zonas: suma
    los valores del final de cada hora, `Minute > 59.5`, que son los del EPW, y en el primer paso de cada día,
    `(Hour == 0) && (TimeStepNum == 1)`, desplaza las medias diarias `Tday_1...Tday_n` y las medias de máxima y mínima
    `Tmid_1...Tmid_3`; no suma los días de calentamiento, `WarmupFlag`); `SetOutdoorMetric_<zona>` (lo ejecuta
    `RunACCIS_<zona>` tras sus entradas: la media recursiva `RMOTa_<zona>` con su α y `Tout_metric` según
    `CustAST_metric`; `'monthly_mean'` sin EPW sería `@FatalHaltEp 6`, pero antes se da `ValueError`); e
    `InitOutdoorMetric` (BeginNewEnvironment: todo a 0, el valor de PMOT antes de que EnergyPlus lo calcule).
  - Arranque (D3): con el EPW, constantes del primer día del primer RunPeriod del IDF (`initial_values`, la serie de
    `outdoor_metrics`, con caché), usadas si el entorno empieza ese día; si no, o sin EPW (con aviso), PMOT en cuanto no
    es 0. Los 12 valores mensuales del EPW van en el programa: el IDF queda ligado a ese EPW.
  - `set_outdoor_metric_code(idf, enabled, epw, rewrite)` añade o quita las entradas, los programas, la línea de
    `RunACCIS_<zona>`, los programas de llamada, las variables globales (un objeto cuya primera variable es
    `Tout_metric`), las salidas `Tout_metric` y `Tout_metric_<zona>` (con `Output:Variable` en las frecuencias de las de
    la temperatura de confort) y cambia `PMOT` por `Tout_metric` en los programas del modelo personalizado
    (`_set_custom_model_lines`: la línea de `SetComfTemp`, `SetAST_CS99_<n>`, la rama propia en `CountHours_<zona>` y en
    `SetVST`). Sin EPW y sin `rewrite`, conserva los programas que ya tenga el modelo (y sus constantes del EPW) si
    guardan días suficientes. `uses_outdoor_metric`, `has_outdoor_metric_code`, `begins_with_weather_file`.
- `accim/sim/ems/program_lines.py`: `SET_COMF_TEMP`, `COUNT_HOURS` y `SET_VST` no cambian (comprobado frente a HEAD);
  nuevas `OUTDOOR_METRIC_VARIABLE`, `SET_COMF_TEMP_OUTDOOR_METRIC`, `COUNT_HOURS_OUTDOOR_METRIC` (la rama de 99 con
  `Tout_metric`), `SET_VST_OUTDOOR_METRIC` y `chain_comfort_standards` (las normas que nombra una cadena); el análisis
  de las ramas pasa a `_branches`, sin cambiar `for_comfort_standards`.
- `accim/sim/ems/setast.py`: `get_setpoint_lines` y `subprograms` admiten `outdoor_metric=True` (las líneas de 99 con
  `Tout_metric`); `CUSTOM_COMFORT_STANDARD`.
- `accim/sim/ems/programs.py`: `set_comfort_standard_code(idf, normas, epw=None)` escribe los programas de las normas
  como antes y llama al final a `set_outdoor_metric_code` (activado si el modelo tiene el código de 99 y alguna zona una
  métrica distinta de `'pmot'`); `code_comfort_standards(idf)` (None si el modelo tiene el código de todas las normas,
  como `add_accis_to_idf`).
- `accim/sim/ems/inputs.py`: tres entradas nuevas tras `CustAST_AHSTall` (`CustAST_metric`, `CustAST_alpha`,
  `CustAST_days`, con `outdoor_metric_only`), que `input_lines(..., outdoor_metric=True)` escribe y `input_values`
  convierte (el nombre de la métrica en su código). `ZONE_ARGUMENTS` las incluye.
- `accim/sim/generation.py`: `GenerationArguments` tiene `custom_outdoor_metric`, `custom_alpha` y `custom_days` (al
  final); `set_combination` escribe siempre las entradas de la métrica, y `set_comfort_standard_code` las quita si
  ninguna zona las necesita.
- `accim/sim/accis.py`: `AddAccis` tiene `custom_outdoor_metric`, `custom_alpha`, `custom_days` y `epw` al final de la
  firma (`_check_outdoor_metric`: errores, avisos de D7 también por zona, `ValueError` de `'monthly_mean'` sin EPW; los
  prompts no las preguntan, y se conservan si se usan); `_write_output_idfs` pasa `epw`. `modify_accis` tiene los
  cuatro al final, con `None` por defecto (conservan los valores de las zonas; `notes/questions.md`): si se da alguno,
  añade las líneas que falten y escribe de nuevo los programas (`rewrite=True`); los modelos de versiones anteriores
  solo admiten `'pmot'`.
- `accim/utils/ems_code.py`: `get_setpoint_ems_code` y `get_setpoint_ems_programs` toman las tres y `epw` y
  `start_date`; con 99 y una métrica distinta de `'pmot'` dan los programas de la métrica (con `<zone>`), sus entradas y
  las líneas con `Tout_metric`.
- `accim/sim/preview.py`: `compute_setpoints` ejecuta los programas de la métrica en cada paso (con `Hour`,
  `TimeStepNum`, `Minute`, `Month`, `WarmupFlag` = 0 y la temperatura exterior interpolada, exacta al final de cada
  hora), y su `Tout_metric` es la de esos programas; argumento nuevo `outdoor_metric_start` ('epw' o 'pmot').
- `accim/utils/verification.py`: `Check4_Tout_metric` (la métrica de cada zona frente a `compute_setpoints`, que
  arranca como el modelo: `begins_with_weather_file`). La v03 decía «frente a `outdoor_metrics()`»: `compute_setpoints`
  ejecuta los mismos programas, y en las pruebas se compara con `outdoor_metrics` y con pandas.
- `accim/data/postprocessing/main.py`: `Table` promedia en el tiempo `EMS:Tout_metric` (antes las habría sumado).
- GUI: en el marco del modelo personalizado, la métrica (lista con su descripción, `forms.CUSTOM_OUTDOOR_METRICS`),
  `custom_alpha`, `custom_days` y el EPW (`epw`, con *Browse...*); `custom_outdoor_metric_arguments`; los pares de la
  tabla de zonas admiten `custom_outdoor_metric=<nombre>`; el código EMS de la GUI incluye la métrica.
- Desviaciones de la v03: el código de la métrica solo está en los IDF cuyas zonas lo necesitan (con `'pmot'` los IDF
  son los de 1.1.0, golden master idéntico); además de `SetComfTemp` y `COUNT_HOURS`, usan `Tout_metric` las consignas
  de 99 y `SetVST` (`SetAppLimits` no compara la métrica en accim); el final de la hora es `Minute > 59.5` porque
  `TimeStepsPerHour`, que la guía del EMS lista, vale 0 en ese punto de llamada con EnergyPlus 25.1 (comprobado con una
  salida EMS de una copia); la prueba de `rmot_alpha(0.8)` frente al RMOT nativo es tras 21 días, no 14 (EnergyPlus
  arranca con la ecuación 19.82 sin dividir por 1 − α⁷: 0,10 K el día 15 en Sevilla desde el 1 de enero, menos de
  0,045 K desde el día 22).
- Pruebas: `tests/core/test_outdoor_metric.py` (34: códigos, avisos y errores de D7; las variantes de los programas;
  el código EMS; con el intérprete y un EPW inventado, frente a pandas: (B.1) recursiva con α 0,8 y 0,7, (B.2) y
  `rolling(n).mean()` desplazado para 7, 30 y 45 días, media diaria y mensual, Te,ref al final del día y de cada hora,
  el RMOT nativo y el arranque con PMOT; AddAccis: los IDF de las demás normas idénticos a los de un AddAccis sin la
  métrica y los objetos del de 99; `modify_accis` añade la métrica y, al volver a `'pmot'`, el modelo es idéntico al
  de referencia; los modelos de 0.x; EnergyPlus 25.1: `rmot_alpha` y `te_ref_nl` del 1/01 al 28/02 por paso, sin
  discrepancias en la comprobación 4 y a menos de 0,05 K del RMOT nativo desde el día 22; y los dos backends
  idénticos con `ndrm` y `daily_mean` arrancando con PMOT).
- Comparaciones con EnergyPlus 25.1 (fuera del repositorio, por paso de tiempo): `rmot_alpha` + `te_ref_nl` (1/01 a
  28/02), `ndrm(7)` + `rmot_7day` (10/06 a 20/07), `monthly_mean` + `daily_mean` (20/03 a 10/05), `rmot_alpha(0,7)` +
  `rmot` sin EPW (1/01 a 28/02) y `rmot_alpha` + `pmot` en modo mixto (1/07 a 10/08): 0 discrepancias en la
  comprobación 4, también en `Check4_Tout_metric`. Backends (`run_ep(backend='ems')` frente a `'api'`, tres de esos
  modelos): todas las columnas idénticas (diferencia máxima 0,0; 8496, 8496 y 5904 filas), 13,5 s frente a 16,2 s,
  12,8 frente a 16,2 y 9,5 frente a 13,1.

## 12. El suelo y el techo de las consignas, y las horas por debajo de unas temperaturas (B5)

La propuesta B5 pide los argumentos `heating_setpoint_floor` (clave `AHSTfloor`) y `cooling_setpoint_ceiling`
(`ACSTceil`) de `AddAccis`, `None` por defecto, aplicados en todas las normas y modos de confort como las últimas
líneas de `SetAST` antes de `ROUNDING` (`if AHST < AHSTfloor; set AHST = AHSTfloor` y `if ACST > ACSTceil; set ACST =
ACSTceil`); la constante `EN16798_TABLE_B2` con el mínimo de calefacción y el máximo de refrigeración por tipo de
edificio y categoría (residencial I–IV: 21,0/25,5, 20,0/26,0, 18,0/27,0, 16,0/28,0; oficina I–IV: 21,0/25,5,
20,0/26,0, 19,0/27,0, 18,0/28,0); la lista opcional `report_hours_below` con los contadores `HoursBelow_<T>_<zona>`;
las clases `HeatingSetpointFloor` y `CoolingSetpointCeiling` del paramétrico; y pruebas en una semana de invierno y
otra de verano. La decisión D5 del brief: no se aplican a las consignas basadas en el PMV (se documenta). Los valores
de la tabla B.2 se han comprobado en UNE-EN 16798-1:2020 (página 49): la tabla está en B.2.1 (edificios con
refrigeración mecánica) y B.2.2 (edificios sin ella, el modelo adaptativo) dice que «durante la estación de invierno,
deben aplicarse los mismos límites de temperatura que los mostrados en la tabla B.2» (página 51); la tabla supone
~1,0 clo en invierno, ~0,5 clo en verano y ~1,2 met.

**Antes.** Los límites de aplicabilidad de cada norma cambian la ecuación de las consignas (modos 1, 2 y 3), pero
nada las acotaba: con el modo 3 de INT EN16798, categoría II, la consigna de calefacción de Sevilla en enero es de unos
18 °C, por debajo de los 20 °C de la tabla B.2.

**Ahora.**

- `accim/sim/ems/setpoint_limits.py` (nuevo):
  - `INPUTS = ('AHSTfloor', 'ACSTceil')`, `PROGRAM_PREFIX = 'ApplySetpointLimits_'`, `HOURS_BELOW_PROGRAM_PREFIX =
    'CountHoursBelow_'`, `HOURS_BELOW_PREFIX = 'HoursBelow_'`.
  - `check_setpoint_limits(suelo, techo, where)` (números o `None`, y suelo < techo), `check_hours_below` (lista de
    números distintos; `None` o `[]`, ninguna), `hours_below_variable(T, zona)` (`HoursBelow_17p5_<zona>` para 17,5, y
    `m` por el signo menos: los nombres del EMS no admiten puntos).
  - `limit_program_lines(suelo, techo)`: las líneas de `ApplySetpointLimits_<zona>`, que acotan `AHST` y `ACST` y
    repiten `ROUNDING`.
  - `set_setpoint_limits_code(idf)`: escribe, actualiza o quita `ApplySetpointLimits_<zona>` según las entradas de cada
    `SetInputData_<zona>`, con la línea `run ApplySetpointLimits_<zona>` justo después de `run SetAST` en
    `RunACCIS_<zona>`, y declara `AHSTfloor` y `ACSTceil` (un objeto `EnergyManagementSystem:GlobalVariable`) si alguna
    zona los tiene. `has_setpoint_limits`, `zone_limits`.
  - `hours_below_lines(zona, T)` y `set_hours_below_code(idf, T, frecuencias)`: el programa `CountHoursBelow_<zona>`
    (`if Occ_count_<zona> > 0` y `if <zona>_OpT < T` → `1*ZoneTimeStep`, como `COUNT_HOURS_NO_APP`), que
    `RunACCIS_<zona>` ejecuta tras `CountHoursNoApp_<zona>`, las variables globales y las salidas EMS `Summed` en
    horas.
- `accim/constants.py`: `EN16798_TABLE_B2`, con los valores de la v03, comprobados en la norma.
- `accim/sim/ems/inputs.py`: `InputVariable.optional`; las entradas opcionales `AHSTfloor` y `ACSTceil` (tras
  `CustAST_days`), que `input_lines` solo escribe si tienen valor, así que los IDF sin ellas no cambian.
  `ZONE_ARGUMENTS` las incluye.
- `accim/sim/generation.py`: `GenerationArguments` tiene `heating_setpoint_floor` y `cooling_setpoint_ceiling`.
- `accim/sim/accis.py`: `AddAccis` tiene los tres argumentos al final de la firma (`_check_setpoint_limits`, también
  por zona; `ValueError` con `setpoint_type='pmv'`, D5; los prompts no los preguntan, `_NOT_ASKED_ARGUMENTS`);
  `set_hours_below_code` antes de las salidas (las salidas estándar y detalladas toman todas las salidas EMS; con
  `'simplified'`, `_add_hours_below_outputs` añade las suyas); `_write_output_idfs` llama a
  `set_setpoint_limits_code` tras `set_combination`. `modify_accis` tiene el suelo y el techo al final, `None` por
  defecto (conservan los de cada zona), y añade las líneas que falten; los modelos de versiones anteriores no los
  admiten.
- `accim/sim/ems/programs.py`: `set_comfort_standard_code` añade primero el código de la métrica exterior de B1 y
  después escribe los programas de las normas, para que los subprogramas `SetAST_CS<n>_<k>` sean siempre los últimos
  programas del modelo y el orden de los programas sea el mismo en todos los IDF de salida (antes, la métrica iba al
  final; solo afecta a los IDF de 99 con una métrica distinta de `'pmot'`, que son nuevos en 1.2.0).
- `accim/utils/ems_code.py`: `get_setpoint_ems_code` y `get_setpoint_ems_programs` toman el suelo y el techo y dan las
  entradas y el programa `ApplySetpointLimits_<zone>` antes de `SetASTnoTol`, con una leyenda. `accim/sim/preview.py`:
  `compute_setpoints` ejecuta ese programa justo después de `SetAST`. `accim/utils/verification.py`: la comprobación 5
  (`Check5_AHSTfloor`, `Check5_ACSTceil`); la 4 ya compara las consignas acotadas, porque toma las entradas de cada
  zona.
- Paramétrico: `param_accis.modify_AHSTfloor` y `modify_ACSTceil` (todas las zonas, con la comprobación del suelo
  frente al techo de cada zona), las clases `HeatingSetpointFloor` y `CoolingSetpointCeiling` de `parameters.py`, y
  los parámetros `heating_setpoint_floor` y `cooling_setpoint_ceiling` de los modelos predefinidos y personalizados
  (`params_dicts`, y las tuplas de la GUI, que deben coincidir).
- GUI: un marco nuevo en *Add the ACCIS* con una lista de los valores de la tabla B.2, que rellena el suelo y el techo
  (vacíos: ninguno; desactivados con las consignas del PMV) y las temperaturas de `report_hours_below`;
  `forms.setpoint_limit_arguments`, `SETPOINT_LIMIT_FIELDS`, `EN16798_TABLE_B2_CHOICES`; el código EMS de la GUI
  incluye el suelo y el techo, también los de cada zona.
- Desviaciones de la v03: las líneas no están al final de los subprogramas de `SetAST`, sino en un programa de cada
  zona que se ejecuta justo después de `SetAST`, acota `AHST` y `ACST` y repite `ROUNDING`: como `ROUNDING` lee `ACST`
  y `AHST` sin redondear y escribe `roundedACST` y `roundedAHST`, el resultado es exactamente el de acotar antes del
  redondeo (comprobado con el intérprete en un año: las consignas son las de acotar y redondear con las fórmulas de
  `ROUNDING`), los subprogramas compartidos no cambian y no hace falta un valor centinela para las zonas sin suelo ni
  techo (una variable nula detiene EnergyPlus); las clases del paramétrico llevan los nombres de la v03, no el nombre
  de la variable EMS como las demás (`ASTtol`...); y los parámetros se registran ya en el paramétrico (C1 añadirá los
  demás).
- Pruebas: `tests/core/test_setpoint_limits.py` (20: la tabla B.2; las comprobaciones y los nombres; las líneas; los
  contadores con el intérprete; con `compute_setpoints`, un semestre con suelo y techo (INT EN16798), solo suelo (INT
  ASHRAE55) y solo techo (ESP CTE, consignas estáticas): las consignas son las de acotar antes de redondear, y las demás
  columnas no cambian; el código EMS; AddAccis: con `None` los IDF son idénticos a los de antes, y con suelo y techo
  solo cambian las entradas, las líneas de `RunACCIS_<zona>`, los programas nuevos y las variables globales; suelo de
  una zona; los errores; las horas por debajo con salidas estándar y simplificadas, y con `'pmv'`; `modify_accis` y el
  paramétrico; los modelos de 0.x; EnergyPlus 25.1: una semana de invierno (1–7/01) y otra de verano (15–21/07) por
  paso de tiempo con suelo 20, techo 26 y horas por debajo de 26, 25 y 24,5 °C: comprobaciones 4 y 5 sin
  discrepancias, el suelo actúa en todos los pasos de invierno y el techo (25,9999 °C) en más del 90 % de los de verano,
  y los contadores son exactamente la duración del paso cuando la zona tiene ocupantes y su temperatura operativa del
  paso anterior está por debajo, decrecientes con T; y los dos backends idénticos) y
  `tests/parametric_and_optimisation/test_setpoint_limit_parameters.py` (2).
- Comparaciones con EnergyPlus 25.1 (fuera del repositorio): con la temperatura operativa del paso actual en lugar de
  la del anterior, los contadores difieren en 5 a 8 pasos por semana, así que el EMS lee la del paso anterior. Backends
  (`run_ep(backend='ems')` frente a `'api'`, las dos semanas por paso de tiempo): 1008 filas y 108 columnas idénticas
  (diferencia máxima 0,0, también en las 18 columnas de las consignas y los contadores), 5,7 s frente a 7,0 s y 4,1 s
  frente a 6,5 s.
- Hallazgo: con un periodo que empieza el 8 de enero, el PMOT de `energyplus_running_means` (E1) es 0,142361 °C mayor
  que el de EnergyPlus todos los días de la semana (`TODO.md`); con el 1 de enero y el 15 de julio, coinciden.

## 13. Los parámetros de los ocupantes, de los índices nuevos y del modelo personalizado en el paramétrico (C1)

La propuesta C1 pide las clases `Clo`, `Met`, `AirVelocity` (con `set_pmv_input_parameters`), `ExpectancyFactor`,
`HeatingSetpointFloor`, `CoolingSetpointCeiling`, `CustAST_metric`, `CustAST_alpha` y `CustAST_days`, con avisos
fuera de los rangos de ISO 7730:2025 §4 (0,8–4 met, 0–2 clo, 0–1 m/s) y de ASHRAE 55 (≤ 1,5 clo), registradas en
`params_dicts.py` y en `get_available_params_apmv_setpoints()`/`get_available_params_accim_custom_models()`, y una
prueba con un diseño de dos puntos de `Clo` que compruebe la schedule de vestimenta de los IDF generados. El brief
cambia `clo`/`met` por `clothing_insulation`/`activity_level` y señala `get_available_params_epmv_setpoints()` como
patrón. Los rangos se han comprobado en ISO 7730:2025 (§4, página 3 de la norma: «M 46 W/m² a 232 W/m² (0,8 met a
4 met); Icl 0 a 0,310 m²·K/W (0 clo a 2 clo)... var 0 m/s a 1 m/s», y el área corporal media A_Du = 1,8 m²) y en la
Engineering Reference 25.2 de EnergyPlus (§19.1: «this average person area of 1.8 m² is used for the body surface
area [in] all thermal comfort models»; 1 met = 58,2 W/m²).

**Antes.** El paramétrico tenía las consignas del aPMV y del ePMV, pero no las entradas del PMV de los ocupantes;
B1 y B5 no tenían parámetros (los de B5 se registraron con B5).

**Ahora.**

- `accim/constants.py`: `PMV_BODY_SURFACE_AREA` (1,8 m²), `PMV_INPUT_RANGES` (la actividad en W/persona, 46–232 W/m²
  por 1,8 m² = 82,8–417,6 W/persona, como el *Activity Level* de las People de EnergyPlus; 0–2 clo; 0–1 m/s) y
  `ASHRAE55_MAX_CLOTHING_INSULATION` (1,5 clo, v03 §11.3).
- `funcs_for_besos/param_apmv.py`: `change_clothing_insulation_all_zones`, `change_activity_level_all_zones` y
  `change_air_velocity_all_zones` (llaman a `set_pmv_input_parameters` con `verbose=False`; `_check_pmv_input` avisa
  fuera de los rangos y da `ValueError` con un valor negativo o que no es un número).
- `funcs_for_besos/param_accis.py`: `modify_CustAST_metric` (el nombre o el código de la métrica; las opciones del
  paramétrico son números), `modify_CustAST_alpha` y `modify_CustAST_days` (redondeado al día entero), con
  `_set_outdoor_metric_input`: comprueba los valores de cada zona (los avisos de D7), escribe la entrada (añadiendo la
  línea que falte) y llama a `set_outdoor_metric_code` si el modelo necesita el código de la métrica o lo tiene. Los
  programas del modelo se conservan si pueden (con los valores del EPW, si `modify_accis` recibió `epw` antes del
  estudio); si no, empiezan con PMOT (aviso) y `'monthly_mean'` da `ValueError`. Con `'pmot'` y sin código, las
  entradas se quedan en `SetInputData_<zona>` como variables locales de Erl (la guía del EMS: las variables no
  declaradas son locales), para que `custom_alpha` o `custom_days` aplicados antes que `custom_outdoor_metric` en una
  muestra se conserven: sin esto, el α de la muestra se perdía al quitar las entradas.
  `drop_invalid_param_combinations` quita las filas con suelo ≥ techo.
- `params_dicts.py`: `clothing_insulation`, `activity_level` y `air_velocity` en `apmv_setpoints_params` y
  `epmv_setpoints_params`; `custom_outdoor_metric`, `custom_alpha` y `custom_days` en `accim_custom_model_params` (y en
  la tupla de la GUI). `main.py`: `sampling_full_set()` aplica `drop_invalid_param_combinations` también a los modelos
  personalizados.
- `parameters.py`: las clases `Clo`, `Met`, `AirVelocity`, `ExpectancyFactor`, `AdaptiveCoefficientCooling`,
  `AdaptiveCoefficientHeating`, `CustAST_metric`, `CustAST_alpha` y `CustAST_days` (las de B5 ya estaban).
- Desviaciones de la v03: los nombres de los parámetros son los de los argumentos de accim (`clothing_insulation`,
  `activity_level` en W/persona, `air_velocity`, `custom_outdoor_metric`...), como pide el brief; el rango de la
  actividad se da en W/persona; las entradas del PMV no son parámetros de los modelos de accim (consignas de
  temperatura); se añaden `AdaptiveCoefficientCooling` y `AdaptiveCoefficientHeating`, que la tabla de la v03 pide si
  no existían; la fábrica `custom_regime_parameters(n)` espera a B2 (`TODO.md`).
- Pruebas: `tests/parametric_and_optimisation/test_pmv_and_metric_parameters.py` (8: el registro y las clases; los
  rangos y sus avisos; los planes sin suelo ≥ techo, también de los modelos personalizados; los modificadores de las
  entradas del PMV en el modelo de ejemplo con el aPMV; el diseño de dos puntos de `clothing_insulation` con
  `sampling_full_set()` y `EvaluatorEP.generate_building` de besos, sin simular: cada IDF tiene sus `Sch_Clo_<people>`
  con su valor; los modificadores de la métrica, en el orden de una muestra, con el redondeo de los días, el anillo de
  45 días, los avisos y los errores; la métrica conserva el EPW de `modify_accis`; los modelos de 0.x), y las listas
  de `test_epmv_parameters.py` y `test_legacy_names.py`.

## 14. Los indicadores de disconfort de largo plazo (D1)

La propuesta D1 pide un módulo de funciones puras de pandas con los métodos del anexo D de CEN/TR 16798-2:2019
(A: horas y % de horas ocupadas fuera del rango; B: grados-hora; C: ponderado por el PPD), `ppd_from_pmv` (ISO 7730),
`deviation_check` (anexo E, tabla E.1) y `hours_below`, y la opción `long_term_indicators=True` de `Table` por zona y
edificio "para los periodos cálido y frío", con `ACSTnoTol`/`AHSTnoTol` como límites por defecto. La decisión D8 del
brief cambia las pruebas: no reproducir la tabla D.1 (necesita calcular el PMV), comprobar los pesos del método B
analíticamente, el método C con el PPD de la fórmula, y `ppd_from_pmv` en 0, ±0,5 y ±1 con la fórmula. Comprobado en
UNE-CEN/TR 16798-2:2019 (páginas 68 a 71: los métodos A, B y C con sus desigualdades, la tabla D.1 y la tabla E.1 con
el ejemplo de 126 h al año, 20 h a la semana y 44 h al mes al 6 %) y en ISO 7730:2025 (cláusula 5, fórmula (5)).

**Antes.** `Table` daba las horas de confort de las consignas de accim (los contadores del EMS), pero no los
indicadores de largo plazo de la norma.

**Ahora.**

- `accim/data/postprocessing/long_term_discomfort.py` (nuevo): `ppd_from_pmv`; `hours_outside_range` (método A:
  `hot_h`, `cold_h`, `hot_pct`, `cold_pct`, `occupied_h`; fuera del rango es por encima del superior o por debajo del
  inferior, con los límites dentro, como en el método B); `degree_hours` (método B: `hot_Kh`, `cold_Kh`);
  `ppd_weighted_hours` (método C: `hot_h`, `cold_h`; un PMV igual al límite superior, que el anexo D no pone en ningún
  caso, se toma como dentro); `deviation_check` y `DEVIATION_LIMITS` (los porcentajes de la tabla E.1, con niveles
  '3%' y '6%' por su porcentaje anual: 25 % de 175 h son 43,75 h, que la tabla redondea a 44 h); `hours_below`; y
  `table_indicators`, los de los métodos A y B de una tabla de `Table`. Las funciones toman Series (o arrays) de cada
  fila, la ocupación (`occupied`: None, booleanos o números como los ocupantes) y las horas de cada fila
  (`timestep_h`: un número o una Series), y dejan fuera las filas con valores ausentes.
- `accim/data/postprocessing/main.py`: `Table(..., long_term_indicators=False)` (al final de la firma; con `True`,
  `ValueError` si `frequency` no es 'timestep' u 'hourly'); al final del constructor, el atributo
  `long_term_indicators`, solo en las tablas que lo piden (así el JSON de las demás no cambia), con una fila por
  simulación (`Source` y las columnas que la describen) y `<zona>_Occupied Hours (h)`, `_Hours Above Upper Limit (h)`,
  `_Hours Below Lower Limit (h)`, sus porcentajes, `_Degree Hours Above Upper Limit (Kh)` y `_Degree Hours Below Lower
  Limit (Kh)` de cada zona y del edificio (`Building_`, la suma de las zonas). Los límites son las salidas EMS de las
  consignas sin tolerancia de cada zona, la temperatura es su temperatura operativa y el tiempo, sus horas ocupadas de
  cada fila (`Occupied Hours_<zona>`); `_JSON_ATTRIBUTES` la incluye.
- GUI: la casilla *Long-term discomfort indicators* de la pestaña *Table and figures* (`forms.TABLE_DEFAULTS`,
  `table_arguments`, que la exige con tablas horarias o por paso), y el registro muestra los indicadores.
- Desviaciones de la v03: las pruebas siguen D8, no la tabla D.1; `Table` da los métodos A y B (no el C, que necesita
  el PMV y sus límites, ni las desviaciones de la tabla E.1, que dependen del periodo) en un atributo con una fila por
  simulación, no como columnas de `Table.df` (cuyas filas son las horas); los periodos cálido y frío son los de la
  norma (por encima y por debajo del rango), no las estaciones (`notes/questions.md`).
- Pruebas: `tests/core/test_long_term_discomfort.py` (9: el PPD de la fórmula, calculado en la prueba; los pesos del
  método B de la tabla D.1 (3, 2, 1 y 1, 2, 3 K) con la ocupación, las horas de cada fila y límites de cada fila; el
  método A con ocupantes, valores ausentes y sin horas ocupadas; los pesos PPD del método C; las desviaciones de la
  tabla E.1 en las horas de trabajo; las horas por debajo; `Table` con un CSV inventado de dos zonas, con y sin
  `rename_cols`, frente al cálculo de cada zona y del edificio; sus errores, y que las demás tablas no tienen el
  atributo), y 2 de la GUI. Con el CSV por paso de tiempo de una simulación de B5, la tabla por paso coincide con el
  cálculo directo desde el CSV (zona 1: 60 h ocupadas, 25,1667 h por encima y 16,7978 K·h).
- Hallazgo: `Table` con `source_frequency='timestep'` y `standard_outputs=True` deja fuera todas las salidas
  (EnergyPlus escribe `(TimeStep)` y el filtro busca `Timestep`); en `TODO.md`.

## 15. Varios regímenes del modelo personalizado (B2)

La propuesta B2 pide la dataclass congelada `CustomRegime` en `accim/sim/arguments.py` (pendiente, ordenada en el
origen, compensaciones de refrigeración y calefacción, los cuatro límites de aplicabilidad, la condición y una
`outdoor_metric` opcional), el argumento `custom_regimes` de `AddAccis`, un programa Erl `SelectCustomRegime` con una
cadena `if/elseif` (el último régimen, 'always') que asigne los coeficientes del primer régimen cuya condición se
cumple sin cambiar `SetComfTemp`, `SetAppLimits`, `ApplyCAT` ni las líneas de las consignas de la norma 99, los
argumentos escalares `CustAST_*` como un régimen 'always' (prueba de regresión: el mismo IDF de salida), `ValueError`
para 'hvac_on'/'hvac_off' sin modo mixto, la fábrica `custom_regime_parameters(n)` del paramétrico y pruebas con dos
regímenes (`metric_below 10` y 'always') del texto Erl y de una semana simulada. La decisión D6 del brief fija la
prioridad: el orden de la lista; el primero que se cumple gana; el último es 'always' o accim añade uno con los
argumentos escalares.

**Antes.** El modelo personalizado tenía un solo juego de coeficientes: las entradas `m`, `n`, `CustAST_ACSToffset`,
`CustAST_AHSToffset`, `CustAST_ACSTall`, `CustAST_ACSTaul`, `CustAST_AHSTall` y `CustAST_AHSTaul` de
`SetInputData_<zona>`, que `SetAppLimits` y `ApplyCAT` copian en `ACSTall`... y `ACSToffset`... (con la compensación
de la categoría) y que `SetComfTemp` y `SetAST_CS99_*` usan.

**Ahora.**

- `accim/sim/arguments.py`: `CustomRegime` (congelada; `__post_init__` comprueba los ocho números, normaliza la
  condición a minúsculas y tuplas, para poder compararlas y usarlas como claves, y exige `outdoor_metric=None`),
  `REGIME_CONDITIONS`, `METRIC_CONDITIONS` y `check_custom_regimes` (lista de `CustomRegime`, o None; un régimen
  'always' que no es el último da `ValueError`, porque los siguientes no se aplicarían nunca). `accim.sim.CustomRegime`
  la importa sin cargar el resto.
- `accim/sim/ems/custom_regimes.py` (nuevo): `regime_program_lines` escribe el programa `SelectCustomRegime_<zona>`:
  `set CustomRegime_<zona> = 0` si el último no es 'always'; las líneas de la estación de refrigeración de
  `SetAST_Master` (`COOLING_SEASON_LINES`, que ponen `CoolingSeason` con el mismo valor que `SetAST_Master` le dará
  después) si alguna condición es de estación; las líneas con que `ApplyAST_<zona>` del modo mixto pone
  `NoH_NoC_reqs` (`program_lines.HVAC_OFF_FROM_COILS`, de las baterías del VRF de accim, o `HVAC_OFF_FROM_LOAD`, de la
  carga a las consignas del termostato con los sistemas existentes, públicas ahora) si alguna es del HVAC; y la cadena
  `if/elseif/else/endif`, que pone las ocho entradas del régimen y `CustomRegime_<zona>` (su número). Las condiciones:
  `CoolingSeason == 1` y `== 0`; `NoH_NoC_reqs == 1` y `== 0`; `PMOT < x`, `PMOT > x` y
  `(PMOT >= x1) && (PMOT <= x2)` (o `Tout_metric` con el código de B1). Los números se escriben sin exponente
  (`numpy.format_float_positional`). `set_custom_regimes` lo escribe en las zonas cuya norma es 99 y lo quita de las
  demás (con la línea `run SelectCustomRegime_<zona>` de `RunACCIS_<zona>`, justo antes de `run SetAppLimits`, la
  variable global y la salida EMS `CustomRegime_<zona>`, promediada y sin unidades, y sus `Output:Variable` a las
  frecuencias de las de la temperatura de confort de la zona); sin regímenes, el IDF queda como sin ellos.
  `custom_regimes_of` y `parse_regime_program` leen los regímenes de las líneas Erl, porque eppy pierde los
  comentarios de los programas al leer un IDF (comprobado). `hvac_off_lines` toma las líneas de `ApplyAST_<zona>`
  (None si no es modo mixto).
- `accim/sim/ems/outdoor_metric.py`: `_set_custom_model_lines` cambia también `PMOT` por `Tout_metric` (y al revés) en
  los programas `SelectCustomRegime_<zona>`, como en los demás del modelo personalizado.
- `accim/sim/accis.py`: `AddAccis(..., custom_regimes=None)` (al final): `ValueError` con `setpoint_type='pmv'`, con
  'hvac_off'/'hvac_on' sin `vrf_mm` ni `ex_mm`, y sin la norma 99 en los IDF de salida ni en `zone_arguments`;
  `_write_output_idfs` llama a `set_custom_regimes` en cada combinación, después de `set_setpoint_limits_code` y antes
  de `set_comfort_standard_code`. `modify_accis(..., custom_regimes=None)`: None conserva los regímenes, una lista los
  pone en las zonas con la norma 99 (también la de la misma llamada; si no hay ninguna, `ValueError` antes de cambiar
  nada) y una lista vacía los quita; los modelos de versiones anteriores solo tienen un régimen.
- `accim/utils/ems_code.py`: `get_setpoint_ems_code` y `get_setpoint_ems_programs` toman `custom_regimes` y
  `script_type` ('vrf_mm' o 'ex_mm', para las condiciones del HVAC); la sección `SelectCustomRegime_<zone>` va antes de
  `SetAppLimits`, con la lista de las condiciones en su título y una leyenda.
- `accim/sim/preview.py`: `compute_setpoints` ejecuta el programa de los regímenes antes de `SetAppLimits` y da la
  columna `custom_regime` (la media de la hora, como la salida); con 'hvac_off'/'hvac_on', `ValueError` (dependen del
  HVAC de la simulación).
- `accim/utils/verification.py`: la comprobación 4 pasa a `compute_setpoints` los regímenes de cada zona y compara
  `CustomRegime_<zona>` (`Check4_custom_regime`); las zonas con condiciones del HVAC quedan sin comprobar (en
  `TODO.md`).
- `accim/data/postprocessing/main.py`: `Table` promedia en el tiempo `EMS:CustomRegime` (`_AVERAGED_OUTPUTS`).
- Paramétrico: `param_accis.modify_custom_regime(idf, value, regime, field)` cambia un coeficiente de un régimen en
  todas las zonas que los tienen (conserva la condición); `params_dicts.custom_regime_parameter` y
  `custom_regime_modifier` (un `functools.partial`, que se puede enviar a otros procesos) para los parámetros
  `custom_regime_<régimen>_<campo>`, que `accis_parameter` construye y `set_parameters` acepta con los modelos
  personalizados; `parameters.CustomRegimeParameter` y `custom_regime_parameters(n)`, que devuelve las clases
  `CustAST_m_1`, `CustAST_n_1`, `CustAST_ACSToffset_1`, `CustAST_AHSToffset_1`, `CustAST_ACSTall_1`,
  `CustAST_ACSTaul_1`, `CustAST_AHSTall_1`, `CustAST_AHSTaul_1`, `CustAST_m_2`... Cierra la tarea de C1.
- GUI: el campo *Regimes (custom_regimes)* en el marco del modelo personalizado (`forms.parse_custom_regimes`,
  `custom_regime_arguments`, `CUSTOM_REGIMES_HINT`): un régimen por línea o separados por punto y coma,
  `condición: pendiente ordenada ...`; el código EMS de la ventana los incluye, con el tipo de script del formulario.
- Desviaciones de la v03 (en `notes/questions.md`, decididas provisionalmente): un programa por zona
  (`SelectCustomRegime_<zona>`, porque las condiciones del HVAC leen los sensores de la zona) en vez de uno solo; el
  programa escribe las entradas `m`, `n`, `CustAST_*` y no `ACSToffset`, `ACSTall`... (que `ApplyCAT` y `SetAppLimits`
  sobrescribirían); el régimen añadido de D6 son las entradas escalares de `SetInputData_<zona>` (sin `else`), no una
  copia congelada; la salida `CustomRegime_<zona>`, que la v03 no pide; `outdoor_metric` de cada régimen sin
  implementar (`ValueError` si no es None, tarea bloqueada en `TODO.md`); los mismos regímenes en todas las zonas del
  modelo personalizado; y la fábrica, con los ocho coeficientes de cada régimen, no los valores de las condiciones.
- Pruebas: `tests/core/test_custom_regimes.py` (20: la comprobación de los regímenes y de la lista; el texto Erl de
  dos regímenes (`metric_below 10` y 'always') y de las demás condiciones, y su lectura; el intérprete de Erl con los
  límites de las condiciones; `compute_setpoints` con dos regímenes, con las estaciones y sin 'always', con la métrica
  de B1 y con un solo régimen igual a los argumentos escalares (el mismo resultado); el código EMS; `AddAccis` (los IDF
  sin regímenes, y los de la otra norma, idénticos byte a byte), `zone_arguments`, la métrica de B1, los errores,
  `modify_accis` y `Table`; y tres con EnergyPlus 25.1), `tests/parametric_and_optimisation/test_custom_regime_parameters.py` (4,
  con un diseño de dos puntos de `custom_regime_1_slope` generado con `EvaluatorEP.generate_building`) y 2 de la GUI.
- EnergyPlus 25.1 (Sevilla): del 1 al 7 de abril, tres regímenes (`metric_below 16`, 'cooling_season' desde el 5 de
  abril y 'always'), por paso de tiempo: `verify_accim_simulation` sin discrepancias en la comprobación 4
  (`Check4_custom_regime`, `Check4_ACST`, `Check4_AHST`, `Check4_ComfTemp` de cada zona, 1008 pasos) y los tres
  regímenes en la semana; del 1 al 7 de junio en modo mixto (`vrf_mm`), 'hvac_off' y 'always': el régimen de cada paso
  es el 1 exactamente cuando las baterías de la zona estuvieron paradas el paso anterior, y las consignas son las de
  `compute_setpoints` del régimen de cada paso; y los backends `ems` y `api` (del 1 al 10 de abril, `vrf_mm`, horario,
  `metric_below 16`, 'hvac_off' y 'cooling_season') dan CSV idénticos (`check_exact=True`). Con `run_ep`
  (`backend='ems'` y `'api'`, por paso de tiempo), los modelos de abril (`vrf_ac`, 1008 filas × 102 columnas) y de junio
  (`vrf_mm`, 1008 × 113) tienen una diferencia máxima de 0,0 (ems 4,7 y 4,3 s; api 6,3 y 6,9 s). Suite completa: 1644
  pasan, 1 omitida; el golden master no cambia.

## 16. Las normas de confort definidas por sus datos (B3)

La propuesta B3 pide un registro de normas de confort en `accim/sim/standards.py`: `ComfortStandardDefinition`
(`standard`, `outdoor_metric`, `regimes`, `category_offsets` con compensaciones asimétricas, `static_setpoints`,
`evidence` y `citation`), `register_comfort_standard()` y `load_comfort_standards(yaml_path)` con el esquema YAML de
la propuesta (con mensajes de error claros); que `program_lines.py` (`SET_COMF_TEMP`, `SET_APP_LIMITS`, `APPLY_CAT`,
`COUNT_HOURS`) y `setpoint_lines.py` construyan su Erl desde el registro para los números ≥ 100, mientras las normas
0–22 y 99 conservan sus líneas literales (prueba de regresión: los IDF de salida de los modelos de ejemplo, idénticos
byte a byte); los archivos `accim/sample_files/comfort_standards/jpn_aqilah2025_fr.yaml` y
`qat_indraganti2018_hvac.yaml` con los datos de la propuesta; un cuaderno How-to; las listas de la GUI desde el
registro; `print_setpoint_ems_code` con el bloque `evidence`; la documentación, `CHANGELOG.md` y `DEVLOG.md`. Las
decisiones D1 (el 23 es para JPN Aqilah 2025 integrada, B4; los números ≥ 100, para las normas de YAML) y D11 (los dos
ejemplos de la v03; el bloque `evidence`, obligatorio) del brief la completan.

**Antes.** Una norma nueva exigía tocar `standards.py` (`COMFORT_STANDARDS`), las cadenas `if ComfStand == ...` de
`program_lines.py` (`SET_COMF_TEMP`, `SET_APP_LIMITS`, `APPLY_CAT`, `COUNT_HOURS`, `SET_VST`), las líneas de sus
modos de confort en `setpoint_lines.py` (`SETPOINT_LINES`) y `MODULAR_COMFORT_MODES` de `setast.py`, y publicar una
versión.

**Ahora.**

- `accim/sim/standards.py`: `FIRST_REGISTRY_NUMBER = 100`, `DEFINITION_COMFORT_MODES = (0, 1, 2, 3)`;
  `ComfortStandardDefinition` (congelada; `__post_init__` comprueba el número, la etiqueta, que da nombre a los IDF de
  salida y no puede llevar `[]\/:*?"<>|`, la métrica (con `alpha` y `days`, campos añadidos), un solo régimen
  `'always'`, las compensaciones de cada categoría, las consignas estáticas que piden los modos 0 y 1 (calefacción
  menor que refrigeración), el modo 2 solo con las categorías 80 y 90, la evidencia no vacía y la cita);
  `definition_from_mapping` (las claves de los YAML: `number`, `label`, `title`, `citation`, `outdoor_metric`,
  `comfort_temperature`, `applicability`, `categories`, `comfort_modes`, `evidence`; opcionales `alpha`, `days`,
  `static_setpoints`; los mensajes nombran el archivo y la clave); `register_comfort_standard(definition,
  replace=False)` (`ValueError` con un número < 100, uno ya registrado sin `replace` o la etiqueta de otra norma),
  `unregister_comfort_standard`, `registered_comfort_standards`, `comfort_standard_definition`; y
  `load_comfort_standards(path, register=True, replace=False)` (un archivo o una carpeta; importa `yaml` solo al usarse,
  con un `ImportError` que dice cómo instalarlo; nada de un archivo o carpeta que no es válido se registra). También
  `accim.sim.load_comfort_standards`, `register_comfort_standard` y `ComfortStandardDefinition`. `setup.py` pide
  `pyyaml` (besos ya lo instalaba).
- `accim/sim/ems/standard_lines.py` (nuevo): `standard_branches` escribe las ramas `elseif ComfStand == <n>` de
  `SetComfTemp` (`<métrica>*<pendiente>+<ordenada>`; con pendiente negativa, `<ordenada>-<métrica>*<-pendiente>`,
  porque Erl no admite un signo menos tras un signo de multiplicar, ni entre paréntesis: lo comprobó el intérprete de
  Erl de accim, que reproduce el error de EnergyPlus), `SetAppLimits`, `ApplyCAT` (las compensaciones de las
  categorías más las del régimen, y `CATcoolOffset`/`CATheatOffset`) y, si la métrica no es PMOT, `CountHours` y
  `SetVST`; `setpoint_lines`, las de sus modos de confort, como las de las normas integradas (el modo 2, con las
  consignas estáticas de ISO 7730 del código, `ISO7730_STATIC_SETPOINTS`: con la métrica PMOT y los coeficientes de
  ASHRAE 55 dan exactamente `SETPOINT_LINES[(2, 2)]`, y el modo 3 con los de JPN Rijal, `SETPOINT_LINES[(3, 3)]`);
  `add_standard_lines` y `remove_standard_lines` las ponen y quitan de `REGISTERED_BRANCHES`, `SETPOINT_LINES` y
  `MODULAR_COMFORT_MODES`; `metric_variable` (PMOT, RMOT o `Tout_metric`), `needs_outdoor_metric_code`,
  `outdoor_metric_standards` y `standard_inputs` (las entradas `CustAST_metric`, `CustAST_alpha` y `CustAST_days` de las
  zonas de la norma: las de su métrica si la calcula el EMS, y 'pmot' si no).
- `accim/sim/ems/program_lines.py`: `REGISTERED_BRANCHES` y las funciones `set_comf_temp_lines`,
  `set_app_limits_lines`, `apply_cat_lines`, `count_hours_lines` y `set_vst_lines` (las cadenas literales con las ramas
  del registro al final: antes del último `endif` o del `else`; en `SetVST`, antes de la rama genérica de PMOT), y
  `registered_standards_in`. Sin normas registradas devuelven las constantes de siempre.
- `accim/sim/ems/programs.py`: `set_comfort_standard_code`, `code_comfort_standards` y `accis_programs` usan esas
  funciones; `_set_vst_registered_branches` deja en `SetVST` las ramas de las normas del IDF; `add_comfort_standard_code`
  toma `epw` (así `modify_accis` con `epw` ya no avisa de que la métrica empieza con PMOT antes de escribirla con el
  EPW).
- `accim/sim/ems/outdoor_metric.py`: `metric_comfort_standards()` (99 y las registradas cuya métrica calcula el EMS),
  y `_set_custom_model_lines` respeta las ramas del registro en `CountHours` y `SetVST`.
- `accim/sim/ems/inputs.py`: `input_values` da a las zonas de una norma registrada las entradas de su métrica.
  `accim/sim/accis.py`: `modify_accis` se las da también a las zonas que la conservan, y escribe el código EMS de la
  métrica cuando alguna zona lo necesita. `accim/sim/generation.py`: las categorías y modos de las registradas.
- `accim/utils/ems_code.py`: la cabecera del código EMS da la cita, la métrica, las consignas estáticas y la
  evidencia (`_definition_lines`), y el código, los programas de la métrica (con `epw`, empezando con el EPW).
  `accim/sim/preview.py` (`compute_setpoints`) y `accim/utils/verification.py` (comprobación 4, también
  `Check4_Tout_metric`) funcionan con ellas.
- Paramétrico: `param_accis.modify_ComfStand` da a las zonas la métrica de la norma registrada (`_set_outdoor_metric_inputs`);
  `get_valid_param_combinations` y `drop_invalid_param_combinations` incluyen sus categorías y modos; y los procesos de
  las simulaciones en paralelo, que no tienen el registro del proceso principal, lo reciben: `run_parametric_simulation`
  pasa las definiciones a `_run_single_evaluation_worker` (`comfort_standards`) y `run_optimisation` las deja en el
  evaluador (`_accim_comfort_standards`), que `_patched_eval_func` registra (`patches._register_comfort_standards`).
- GUI: el botón *Load comfort standards (YAML)...* de la pestaña *1. Add the ACCIS* (`tasks.load_comfort_standards`,
  con `replace=True`; los errores, en un diálogo) y `refresh_standards`, que rehace la lista (conservando la selección)
  y las opciones de la tabla de zonas; el EPW se habilita con las normas registradas cuya métrica calcula el EMS
  (`forms.registered_metric_standards`, `weather_file_arguments`), también para el código EMS de la ventana; la
  sesión guarda los YAML cargados (`comfort_standard_files`) y, al abrirla, los carga de nuevo y lista los que no
  encuentra y las normas que siguen sin registrar.
- Ejemplos: `accim/sample_files/comfort_standards/jpn_aqilah2025_fr.yaml` (101, con los datos de la v03: métrica
  `rmot_alpha` con α 0,8, `Tc = 0,38·Trm + 16,9`, aplicabilidad de 5 a 30 °C, ±1,5 K (90 %) y ±2,0 K (80 %), modos 0 a
  3, consignas estáticas 20/28 °C de D2 y la evidencia) y `qat_indraganti2018_hvac.yaml` (102, con la ecuación, la
  cita y la evidencia de la v03, y vacías la métrica, la aplicabilidad, las categorías y los modos, que la v03 no da:
  `load_comfort_standards` lo rechaza; tarea bloqueada en `TODO.md`). El cuaderno How-to
  `jupyter_notebooks/comfort_standards_registry/using_comfort_standard_registry.ipynb` (con copias del modelo, el EPW
  y los dos YAML) registra JPN Aqilah 2025, muestra el rechazo de Qatar y el código EMS con la evidencia, compara sus
  consignas con las de JPN Rijal (3) sin EnergyPlus, simula un año con las dos (EnergyPlus 25.1, `vrf_mm`) y lo
  verifica (comprobación 4 sin discrepancias en 8760 horas, también `Tout_metric`); su página está en las How-to
  Guides.
- Desviaciones de la v03 (en `notes/questions.md`, decididas provisionalmente): un solo régimen `'always'` por norma;
  el modo 2 solo con las categorías 80 y 90, con las consignas de ISO 7730 del código; las métricas que calcula el EMS,
  a través de las entradas de la zona del modelo personalizado (una zona las conserva si `modify_accis` le da otra
  norma); `load_comfort_standards` registra por defecto; el YAML de Qatar, incompleto; y, además de lo que pide el
  prompt, las ramas de `SetVST`, los campos `alpha` y `days`, el paramétrico y sus procesos en paralelo.
- Pruebas: `tests/core/test_comfort_standard_registry.py` (los dos YAML; el esquema, con 22 errores; las definiciones;
  la carga de archivos y carpetas; el registro; las líneas Erl, también con pendiente negativa en el intérprete; que
  las cadenas de las normas integradas no cambian y su código EMS tampoco; la evidencia; `compute_setpoints` frente a
  la fórmula y en los cuatro modos fuera de los límites; `AddAccis`, cuyos IDF de la norma 1 son idénticos byte a byte
  con y sin el registro; `modify_accis`; dos con EnergyPlus 25.1: la comprobación 4 y los dos backends),
  `tests/parametric_and_optimisation/test_registered_comfort_standards.py` (combinaciones válidas, los procesos de las
  simulaciones en paralelo y de la optimización, `modify_ComfStand` y un plan generado con `EvaluatorEP`) y 2 de la
  GUI.
- Backends con `run_ep` (`ems` y `api`, por paso de tiempo, 1008 filas, sin cargar el registro): JPN Aqilah 2025 en
  abril (`vrf_ac`, categoría 80, modo 1; 103 columnas), en junio (`vrf_mm`, 90, modo 3; 114) y una norma 102 con RMOT
  y límites 15–25 °C en enero (`vrf_ac`, 90, modo 2: las estáticas de ISO 7730, 24/20 °C; 100): diferencia máxima 0,0
  en todas las columnas. Suite completa: 1695 pasan, 1 omitida (y después, con la sesión de la GUI, las 130 pruebas de
  la GUI); el golden master no cambia.

## 17. JPN Aqilah 2025, la norma de confort 23 (B4)

La v03 da la base de la propuesta B4 (Aqilah, Rijal, Yoshida y Nicol, 2025: `Tc = 0,38·Trm + 16,9`, ecuación 8, con
`Trm` la media móvil de α = 0,8 de McCartney y Nicol, ecuación 7; aplicable de 5 a 30 °C; bandas de ±1,5 K (90 %) y
±2,0 K (80 %), conclusiones 5 y 6) y su decisión de diseño (la norma 3 no cambia; una norma 23 `JPN Aqilah2025`, o el
YAML de B3; las diferencias con la 3 en la documentación; consignas estáticas de 20/28 °C como valores del usuario,
configurables), sin prompt. Las decisiones D1 (la 23 es JPN Aqilah 2025) y D2 (20,0/28,0 °C por defecto,
configurables, documentadas como elección del usuario) del brief la completan.

**Antes.** Las normas integradas eran la 0 a la 22 y la 99, con su código EMS literal; JPN Aqilah 2025 solo existía
como norma definida por sus datos (el YAML 101 de B3).

**Ahora.**

- `accim/sim/standards.py`: la norma 23 (`JPN Aqilah2025`, `23 = JPN Aqilah2025`, categorías 80 y 90, modos 0 a 3)
  entre la 22 y la 99; `built_in_definitions()` con su `ComfortStandardDefinition` (métrica 'rmot', régimen
  0,38/16,9 con límites 5–30, compensaciones ±2,0 (80) y ±1,5 (90), estáticas (20,0, 28,0), la evidencia y la cita
  de la v03) y `definition_of(número)` (la integrada o la del registro; `comfort_standard_definition` sigue siendo solo
  la del registro).
- `accim/sim/ems/program_lines.py`: `BUILT_IN_BRANCHES[23]` (`SetComfTemp` con `RMOT*0.38+16.9`, `SetAppLimits`,
  `ApplyCAT`, `CountHours` y `SetVST` con RMOT), que las funciones de B3 añaden al final de las cadenas antes que las
  del registro (`_all_branches`; `registered_standards_in` también las reconoce); `setpoint_lines.py`:
  `SETPOINT_LINES[(23, 0..3)]`; `setast.py`: `MODULAR_COMFORT_MODES[23]`. Las cadenas literales de la 1.1.0 no
  cambian, así que tampoco las cadenas filtradas de los IDF de `AddAccis` de las demás normas (y B1 y B3 siguen
  reconociendo los modelos de la 1.1.0). Una prueba comprueba que estas líneas literales son las que escribe
  `accim.sim.ems.standard_lines` desde la definición, y que los modos 2 y 3 son los de JPN Rijal con RMOT y los
  coeficientes de la ecuación 8.
- `accim/sim/generation.py` (`_generates` con `definition_of`); `accim/utils/ems_code.py` (la cabecera de la norma
  integrada definida por sus datos, con su métrica, estáticas y evidencia); `accim/sim/accis.py` y
  `param_accis.modify_ComfStand` (`ValueError` con los modelos de versiones anteriores, que no tienen el código de la
  23 ni el del registro); `param_accis.get_valid_param_combinations` y `drop_invalid_param_combinations` (23: [[80, 90],
  [0, 1, 2, 3]]); las listas de normas de los docstrings y de `README.md`.
- Golden master: las 22 configuraciones de `AddAccis` no cambian; las de las funciones en memoria (`s01`–`s06` y
  `s09`), cuyos modelos tienen el código de todas las normas, solo ganan el de la 23 (sin líneas quitadas, comprobado
  con `difflib`) y se han escrito de nuevo con `--update-golden`; `tests/core/golden_master/README.md` lo explica.
- Pruebas actualizadas porque cambia el conjunto de normas integradas: `test_comfort_standard_code.py` y
  `test_outdoor_metric.py` (las cadenas completas son las de las funciones), `test_ems_code.py`, `test_prompts.py` y
  `test_zone_arguments.py` (24, no 23, como norma que no existe) y `test_comfort_standard_registry.py`.
- Documentación: la sección 4.2 del uso detallado (tabla de argumentos, lista y tabla de normas, un párrafo y una tabla
  de las diferencias con JPN Rijal, la transcripción de las preguntas), 4.2.5 y 4.3 (la tabla completa de consignas no
  tiene la 23: tarea en `TODO.md`).
- Decisiones provisionales (en `notes/questions.md`): la media móvil es la RMOT de EnergyPlus (CEN 15251, α = 0,8),
  como en INT EN16798, no la `rmot_alpha` de B1 del YAML; las estáticas se configuran con una norma definida por sus
  datos con los mismos datos, sin argumentos nuevos (tarea bloqueada en `TODO.md`); sin cuaderno How-to (la v03 no lo
  pide; el de B3 compara el mismo modelo con JPN Rijal).
- Pruebas: `tests/core/test_jpn_aqilah2025.py` (13: el catálogo y la definición, igual a la del YAML salvo la
  métrica; el código EMS literal frente al generador de B3 y frente a JPN Rijal; el código EMS con la evidencia;
  `compute_setpoints` frente a la fórmula en los modos 0 a 3, con las estáticas en el primer paso; las combinaciones
  del paramétrico; `AddAccis`, con los IDF de la norma 1 idénticos byte a byte; `modify_accis`; los modelos de
  versiones anteriores; y dos con EnergyPlus 25.1: del 1 al 7 de enero, la comprobación 4 sin discrepancias en 1008
  pasos y los 28 °C estáticos en el primer paso; y los dos backends).
- Backends con `run_ep` (`ems` y `api`, por paso de tiempo, 1008 filas): enero (`vrf_ac`, categoría 90, modo 1; 100
  columnas), abril (`vrf_mm`, 90, modo 2; 111) y junio (`vrf_mm`, 80, modo 3; 111): diferencia máxima 0,0 en todas las
  columnas. Suite completa: 1707 pasan, 1 omitida y 2 fallan, dos pruebas más que tomaban la 23 como norma inexistente
  (`test_zone_arguments.py`, ahora la 24) y las cadenas de un modelo de `add_accis_to_idf` como las literales
  (`test_outdoor_metric.py`); corregidas, sus dos archivos pasan (65).

## 18. Los objetivos de confort de largo plazo (C2)

La v03 pide en `objectives.py`, reutilizando D1, `hours_outside_range` (método A), `degree_hours` (método B) y
`ppd_weighted_hours` (método C) de CEN/TR 16798-2:2019 (anexo D), por zona y edificio y por periodo cálido y frío, con
las categorías de EN 16798-1 como rangos, y los criterios de desviación admisible de la tabla E.1 (3 %/6 % anual,
12 %/25 % mensual, 20 %/50 % semanal) como restricciones de la optimización; sin prompt, y el brief no la ajusta.

**Antes.** Los indicadores de largo plazo solo se calculaban después de las simulaciones (D1:
`accim.data.postprocessing.long_term_discomfort` y `Table(long_term_indicators=True)`), y los reductores de
`objectives.py` (sumas, medias y el estado de confort de EnergyPlus) no los daban.

**Ahora.**

- El problema: los reductores de besos reciben una sola salida (`EPResults`) cada uno, y los indicadores necesitan a la
  vez la temperatura operativa, los límites y los ocupantes. Así que los cuenta el EMS.
- `accim/sim/ems/long_term_discomfort.py` (nuevo): con `report_long_term_discomfort=True`, cada zona tiene el programa
  `CountLongTermDiscomfort_<zona>`, que `RunACCIS_<zona>` ejecuta justo después de `CountHoursNoApp_<zona>`, y que en
  cada paso ocupado pone `Hours Above Upper Limit_<zona>` y `Hours Below Lower Limit_<zona>` (método A: la duración del
  paso si la temperatura operativa supera la consigna de refrigeración sin la tolerancia, `ACSTnoTol`, o queda por
  debajo de la de calefacción, `AHSTnoTol`) y `Degree Hours Above Upper Limit_<zona>` y `Degree Hours Below Lower
  Limit_<zona>` (método B: la diferencia por esa duración, en Kh), y 0 sin ocupantes; son salidas sumadas. El edificio
  tiene las sumas de sus zonas (`..._Building`), que suma el programa `CountLongTermDiscomfort_Building` (una zona por
  línea), cuyo gestor de llamadas va después de los de las zonas (los gestores del mismo punto de llamada se ejecutan
  en el orden del IDF, como ya supone `programs.py`). Los límites son los de los contadores de horas del ACCIS y de
  `Table(long_term_indicators=True)` de D1; con INT EN16798 (1), los de las categorías de EN 16798-1 dentro de su
  aplicabilidad. `set_long_term_discomfort_code(idf, frequencies)` los añade a un modelo de `add_accis_to_idf`.
- `accim/sim/accis.py`: el argumento `report_long_term_discomfort` (False por defecto) de `AddAccis` y
  `add_accis_to_idf` (`ValueError` si no es booleano o con `setpoint_type='pmv'`, cuyas zonas no siguen las consignas
  del ACCIS); con `output_type` 'simplified' se añaden sus `Output:Variable` (`_request_outputs`, que ahora usa también
  `_add_hours_below_outputs`); 'standard' y 'detailed' ya piden todas las salidas del EMS, y 'custom' conserva las
  elegidas.
- `accim/parametric_and_optimisation/objectives.py`: los reductores `hours_outside_range` (método A) y `degree_hours`
  (método B) suman esas salidas: comprueban que la salida es una de ellas (por el nombre `EMS,<salida>_<zona>` de besos)
  y sus valores como `checked_sum_results`; `deviation_constraint_bound(horas ocupadas, periodo, nivel)` da la cota de
  una restricción en el formato de besos y platypus (`'<=126.0'` con 2100 h, `'yearly'` y `'6%'`), con la nueva
  `deviation_limit` de D1, que ahora usa `deviation_check` (mismo resultado). `accim/parametric_and_optimisation/main.py`:
  las cuatro clases del paramétrico pasan `report_long_term_discomfort` a `add_accis_to_idf`.
- `accim/utils/verification.py`: la comprobación 6 de `verify_accim_simulation` (cada zona, desde sus horas ocupadas,
  su temperatura operativa del paso anterior y sus consignas sin la tolerancia; el edificio, como la suma de sus zonas;
  por paso de tiempo, sin el primer paso de cada entorno).
- GUI: una casilla en el marco del suelo y el techo de las consignas de la pestaña de `AddAccis`, desactivada (y
  omitida) con las consignas basadas en el PMV.
- EnergyPlus escribe en mayúsculas las unidades de las variables de salida del EMS (el campo no tiene `\retaincase`):
  los grados-hora salen como `[KH]`.
- Documentación: la sección 4.2.6 del uso detallado (nueva) y las 4.2 (tabla de argumentos), 4.6.1 (comprobación 6),
  4.7.4 y 4.10; la página del paramétrico (los objetivos y la restricción con la tabla E.1).
- Decisiones provisionales (en `notes/questions.md`): el EMS cuenta los indicadores, a petición, con el rango de las
  consignas sin la tolerancia del ACCIS y las sumas de las zonas para el edificio; la cota de la restricción es la del
  periodo simulado (el criterio anual), y los criterios semanal y mensual se comprueban después de las simulaciones
  (tarea en `TODO.md`); el método C no se cuenta, porque necesita un PMV y unos límites que debe elegir el autor
  (tarea bloqueada en `TODO.md`); TM52 y TM59, fuera de alcance (D12, tarea en `TODO.md`).
- Pruebas: `tests/core/test_long_term_discomfort_counters.py` (22: las líneas Erl frente a las funciones de D1 en el
  intérprete de accim, también con la consigna de calefacción por encima de la de refrigeración; el edificio como suma;
  los objetos de `add_accis_to_idf` y de `AddAccis` con 'standard' y 'simplified'; los errores; los modelos de
  versiones anteriores; y con EnergyPlus 25.1: una semana de invierno y otra de verano por paso de tiempo, con la
  comprobación 6 sin discrepancias y los totales de las funciones de D1; las demás salidas no cambian; y los dos
  backends); `tests/parametric_and_optimisation/test_objectives.py` (6: los reductores, sus errores, las cotas de la
  tabla E.1 también con platypus, los reductores con los resultados de besos de una semana simulada y las clases del
  paramétrico); `tests/core/test_long_term_discomfort.py` (`deviation_limit`); y la GUI. El golden master no cambia.
- Backends con `run_ep` (`ems` y `api`, por paso de tiempo, 1008 filas): enero (`vrf_ac`, INT EN16798, categoría 2,
  modo 3; 112 columnas), abril (`vrf_mm`, categoría 1, modo 2, HVACmode 1; 123) y julio (`vrf_mm`, INT ASHRAE55,
  categoría 80, modo 3, HVACmode 2; 123): diferencia máxima 0,0 en todas las columnas. Un estudio paramétrico de dos
  simulaciones (categorías I y III, del 1 al 7 de julio) con los reductores nuevos da los totales de los CSV de cada
  simulación (10,17 h y 2,31 Kh por encima con la categoría I; 0 con la III). Suite completa: 1738 pasan y 1 omitida;
  la documentación, con los mismos avisos que antes (59).

## 19. Los archivos climáticos futuros con pyfwg (E4)

La v03 pide que `accim.data.morphing.morph_epws()` delegue opcionalmente en pyfwg (Future Weather Generator) y acepte
los TMY de pyweatherfiles, solo si están instalados (`accim[weather]`), y un cuaderno: EPW presente → EPW futuros →
`run_ep` → `Table` con los indicadores de D1; sin prompt, y el brief no la ajusta.

**Antes.** `morph_epws` ejecutaba el Future Weather Generator con Java desde la línea de órdenes, con 8 argumentos
posicionales (los de una versión anterior de la herramienta), movía cada EPW a una carpeta con su nombre, renombraba
los EPW de cada escenario (`<EPW>_<escenario>.epw`) y los devolvía a la carpeta de trabajo.

**Ahora.**

- `accim/data/morphing.py`: el argumento `engine` (`'java'` por defecto, como antes; `'pyfwg'`) y `pyfwg_arguments`.
  Con `'pyfwg'`, `_morph_with_pyfwg` importa pyfwg (con un `ImportError` que dice cómo instalarlo), comprueba con
  `pyfwg.detect_fwg_tool` que la herramienta es la global (`ValueError` con la de Europa o las CORDEX; si pyfwg no la
  identifica, la deja a pyfwg) y llama a `pyfwg.morph_epw_global` para cada EPW, que se queda donde está: la herramienta
  escribe en una carpeta con su nombre junto a él, y los EPW futuros se renombran y se mueven junto al original con
  `_move_scenario_epws`, la misma función que usa ahora el motor de Java (sin cambiar lo que hace). Las opciones
  `fwg_options_*` pasan a pyfwg como `fwg_gcms` (lista), `fwg_create_ensemble`, `fwg_month_transition_hours`,
  `fwg_use_multithreading`, `fwg_interpolation_method_id` y `fwg_limit_variables`, y se muestra la salida de la
  herramienta, como con Java; `pyfwg_arguments` da los demás argumentos de `morph_epw_global` (`fwg_version`,
  `fwg_add_uhi`...), comprobados con su firma, y no los de los archivos, que fija `morph_epws`. Si la herramienta no
  escribe ningún EPW futuro de un EPW (pyfwg registra el error y sigue), `RuntimeError` al final, después de los demás.
  Las constantes `SCENARIOS` (los de pyfwg: `GLOBAL_SCENARIOS` × `ALL_POSSIBLE_YEARS`), `DEFAULT_GCMS` (los modelos de
  antes, todos en `pyfwg.DEFAULT_GLOBAL_GCMS`) y `ENGINES`; una docstring del módulo.
- `setup.py`: el extra `weather` (`pyfwg>=0.4.0`, `pyweatherfiles`), el de la v03 (E3). accim no importa
  pyweatherfiles: sus EPW (`HourlyEPWConverter`) se transforman por su ruta con `engine='pyfwg'`.
- La API de pyfwg se ha leído en su código instalado (0.4.0, de PyPI). Su orden para la versión 3 de la herramienta
  tiene 12 argumentos (`_build_command_v3`: también el desplazamiento de la desviación típica, el ajuste de la hora
  solar, el modelo de irradiación difusa y la isla de calor), y las versiones 4 y 5 usan clave y valor: la orden del
  motor de Java de accim puede no ser la de las versiones actuales (tarea en `TODO.md`, para comprobar con el jar).
- Documentación: la sección 4.5.1 del uso detallado (nueva) y la sección 2 (el extra); `tests/README.md`.
- Decisiones provisionales (en `notes/questions.md`): pyfwg a petición (`engine`), no siempre que esté instalado; solo
  la herramienta global; los TMY de pyweatherfiles, como EPW por su ruta. El cuaderno y la prueba con la herramienta
  esperan al jar, que no está en este equipo (tarea bloqueada en `TODO.md`).
- Pruebas: `tests/core/test_morphing.py` (10 nuevas: pyfwg simulado, con EPW de la carpeta de trabajo y de otra
  carpeta, sus opciones y `pyfwg_arguments`, los errores, la herramienta global, los fallos, sin pyfwg; los argumentos y
  las constantes frente a pyfwg 0.4.0 instalado; y una con la herramienta, omitida sin `ACCIM_FWG_JAR`). Las 9 de antes
  pasan sin cambios. `tests/core`: 1240 pasan y 2 omitidas; la documentación, con los mismos avisos que antes (59).

## 20. Las consignas del balance térmico adaptativo, ATHB (A4)

La v03 pide (con su prompt, el ajuste del brief y D10) `accim/sim/comfort_hooks.py` con `AthbSetpointHook`, un gancho
`after_programs` del backend de la API de Python que calcula el ATHB-PMV de cada zona con
`pythermalcomfort.models.pmv_athb` (importación perezosa; extra `accim[comfort]`) y busca por bisección (0,1 K) las
temperaturas operativas cuyo ATHB_PMV es la consigna de calefacción y la de refrigeración, escribiéndolas en los
actuadores de las consignas del ACCIS; `apply_athb_setpoints(building, ...)`, que prepara el IDF y devuelve el gancho;
y el argumento `hooks` de `run_ep`, solo con `backend='api'` (`NotImplementedError` en otro caso). Antes de escribirlo
se ha leído `help(ErlController)`: `get(nombre, programa)`, `set(nombre, valor)` y los ganchos
`hook(controller, calling_point)`.

**Antes.** Las consignas basadas en el PMV eran las de `accim.sim.pmv_index` (aPMV, ePMV y PMV, con termostatos de
Fanger y el EMS); el EMS no puede calcular el ATHB, que necesita el PMV completo con el clo y el met adaptados en cada
paso.

**Ahora.**

- `accim/sim/comfort_hooks.py` (nuevo): las ecuaciones del ATHB de pythermalcomfort 4.8.1 (comprobadas en su código
  instalado; son las de la v03): `athb_met` (met − 0,234·trm/58,2), `athb_clo` (10^(−0,17168 − 0,000485·trm +
  0,08176·met_adaptado − 0,00527·trm·met_adaptado)) y `athb_pmv` (el `pmv_athb` del paquete, con un `ImportError`
  que dice cómo instalarlo). `AthbSetpointHook(zonas, athb_cooling_setpoint=0.5, athb_heating_setpoint=-0.5, met=1.1,
  air_speed=0.1, clo='adaptive', tolerance_k=0.1, max_iterations=20, temperature_range=(10, 30))`: en
  `BEGINTIMESTEPBEFOREPREDICTOR`, tras los programas del ACCIS, lee `RMOT` y los sensores de cada zona, busca por
  bisección (las dos consignas a la vez, con arrays de numpy) las temperaturas operativas cuyo ATHB_PMV (con la
  temperatura del aire y la radiante iguales a ella y la humedad de la zona) es cada consigna, dentro del rango (sus
  límites fuera de él; el de ISO 7730:2025 para el PMV), y las da a `AHST_Act_<zona>` y `ACST_Act_<zona>`; pone
  `ATHB_PMV_<zona>` (de la temperatura del aire y la radiante de la zona), `ATHB_clo_<zona>` y `ATHB_met_<zona>`. Se
  puede enviar a los procesos de las simulaciones (pickle). `apply_athb_setpoints`: con el ACCIS de accim 1.0.0 o
  posterior y climatización completa (`ValueError` en modo mixto, cuyas ventanas siguen las consignas del ACCIS, sin el
  ACCIS o dos veces), añade los sensores `ATHB_MAT_<zona>`, `ATHB_MRT_<zona>` y `ATHB_RH_<zona>` (con la clave del
  sensor `<zona>_OpT`), las variables globales y las salidas del EMS (promediadas) y sus `Output:Variable`.
- `accim/run/run.py`: `run_ep(..., hooks=None)`; con `backend='api'`, los pasa como `after_programs` a
  `run_simulations`; con `'ems'`, `NotImplementedError`.
- `setup.py`: el extra `comfort` (`pythermalcomfort>=4.8; python_version >= "3.11"`): pythermalcomfort 4.8.1 exige
  Python 3.11 o posterior, y accim admite 3.9.
- Documentación: la sección 4.9.1 del uso detallado (nueva) y la 4.9 (`hooks`), la sección 2 (el extra) y la API.
- Decisiones provisionales (en `notes/questions.md`): solo climatización completa; las consignas en todos los pasos
  (como el ACCIS); el rango de 10 a 30 °C; el ATHB_PMV de cada zona con su temperatura del aire y radiante; en el
  primer paso de cada entorno la media móvil es 0, como para el ACCIS; sin la caché de la v03 (rendimiento: ~1 ms por
  zona y paso). Desviación de la prueba (3) de la v03 (ATHB_PMV dentro de las consignas en las horas con climatización):
  en el modelo de ejemplo el VRF supera la consigna de refrigeración hasta 1 K mientras refrigera (como con las
  consignas del ACCIS), y el ATHB_PMV de la zona usa su temperatura del aire y radiante, así que no se cumple de forma
  estricta; las pruebas comprueban en su lugar que las consignas de las schedules son las de la bisección con los
  sensores de la zona, y el clo y el met los de la media móvil. Los argumentos del gancho no se guardan en el modelo:
  `verify_accim_simulation` no comprueba estas consignas (tarea en `TODO.md`).
- Pruebas: `tests/core/test_comfort_hooks.py` (12: las ecuaciones, también frente a pythermalcomfort; la bisección y
  sus límites; el gancho con un controlador falso; sus argumentos; pickle; sin pythermalcomfort; `apply_athb_setpoints`
  y sus errores; `run_ep` con `hooks` y el EMS; y con EnergyPlus 25.1: una semana con `run_ep(backend='api',
  hooks=[gancho])`, cuyas consignas son las de la bisección con la humedad y la media móvil del paso anterior, y el
  mismo modelo sin el gancho con los dos backends, idénticos). Suite completa: 1759 pasan y 2 omitidas; la
  documentación, con los mismos avisos que antes (59).

## 21. Las consignas de la temperatura efectiva estándar (SET) y del PPD (A6)

La v03 (A6, sin prompt) da dos vías para las consignas de la SET: (a) un control proporcional en Erl de la consigna a
partir de la SET del paso anterior (k ≈ 0,8, con saturación; con retardo y posible oscilación) y (b) un gancho del
backend de la API con `pythermalcomfort.models.set_tmp` y bisección (exacto); las del PPD, con A2 (las consignas del
PMV de las categorías de ISO 7730:2025, tabla A.1: PPD < 6, 10, 15 y 25 % ↔ PMV ±0,2, 0,5, 0,7 y 1,0); y nombra el
cooling effect, sin diseño. Prioridad baja hasta tener A4.

**Antes.** No había consignas de la SET; las del PMV (`apply_pmv_setpoints`, A2) ya daban las del PPD de las
categorías, sin decirlo la documentación (ni la categoría IV).

**Ahora.**

- `accim/sim/comfort_hooks.py`: `standard_effective_temperature` (el `set_tmp` de pythermalcomfort, sin sus límites de
  entradas ni redondeo); `SET_TEMPERATURE_RANGE` (10–40 °C, los límites de pythermalcomfort); `SetSetpointHook(zonas,
  set_cooling_setpoint, set_heating_setpoint, met, clo, air_speed, position='standing', ...)` (sin valores por defecto
  para las consignas, el met, el clo ni la velocidad del aire, que la v03 no da; avisa fuera de los límites de
  pythermalcomfort); `apply_set_setpoints` (solo el sensor `SET_RH_<zona>`, sin variables globales ni salidas, así que
  no tiene `output_frequencies`; excluye el ATHB, que fija los mismos termostatos). La bisección y la preparación del
  modelo se comparten con el ATHB (`_bisect`, `_model_zones`, `_add_hook_objects`).
- El SET de pythermalcomfort detiene EnergyPlus con una violación de acceso (código -1073741819) en su primera llamada
  desde un callback de la API (un gancho que solo lo llama), también con un calentamiento previo y en un hilo con una
  pila de 64 MB; `pmv_athb` sí funciona. (Corregido por G3, sección 25: el fallo es propio de este entorno, Python
  3.14.3 con numba 0.68.1, y se da en la primera llamada de `set_tmp` en un proceso que ya ha cargado la biblioteca
  de la API de EnergyPlus, dentro de un callback o no; una llamada antes de cargarla lo evita, y la revisión de la
  1.2.0 lo ejecutó en los callbacks con Python 3.12 y numba 0.68.1.) Como, con las demás entradas fijas, las consignas solo dependen de la humedad
  relativa, el gancho las calcula por bisección para cada humedad de 0 a 100 % (cada 1 %) al crearse, en el proceso
  principal, y en los callbacks las interpola con la humedad de cada zona (`setpoints_of_humidity`). No hay salida de
  la SET de las zonas (tarea en `TODO.md`).
- Documentación: la sección 4.9.2 del uso detallado (nueva) y la 4.8 (las categorías del PPD, con la IV); en
  `accim/run/run.py`, la de `hooks` de `run_ep` (el gancho de la SET; los mismos ganchos en todas las simulaciones de
  la carpeta).
- Decisiones provisionales (en `notes/questions.md`): solo la vía (b), con la tabla; la vía (a) y el cooling effect
  esperan al autor (tarea bloqueada en `TODO.md`). Los argumentos del gancho no se guardan en el modelo (como en A4):
  ni `verify_accim_simulation` ni la GUI tratan estas consignas (la tarea de A4 y A6 en `TODO.md`).
- Pruebas: `tests/core/test_comfort_hooks.py` (6 nuevas: la SET frente a pythermalcomfort, también sentado; la
  bisección y sus límites; la tabla, su interpolación y el gancho con un controlador falso, y pickle; sus argumentos y
  avisos; `apply_set_setpoints` y la exclusión con el ATHB; y una semana con EnergyPlus 25.1 y
  `run_ep(backend='api', hooks=[gancho])`, cuyas consignas son las de la tabla con la humedad del paso anterior y,
  dentro de la tolerancia, las de la bisección exacta). Suite completa: 1765 pasan y 2 omitidas; la documentación, con
  los mismos avisos que antes (59). El código del EMS no cambia (solo se añaden sensores al aplicar las consignas), así
  que no hay comparación nueva de backends: la de A4 (el modelo sin gancho, idéntico con los dos) sigue pasando.

## 22. Las salidas opcionales del ACCIS y del ATHB en `Table` (D2, completada)

La v03 pide en D2 que `Table` reconozca también `ATHB_PMV_<zone>`, `Tout_metric` y `HoursBelow_*_<zone>` en el
renombrado y en las figuras y `wrangled_table` (unidades: adimensional, °C, h). Eran salidas de A4, B1 y B5, que no
existían cuando se hizo D2 (sección 7), así que quedó una tarea en `TODO.md`, con `CustomRegime_<zona>` de B2. Con
todas hechas, se ha completado, y con las salidas de C2, que son del mismo tipo.

**Antes** (comprobado el 2026-11-10 con tres días de abril del modelo de ejemplo con el modelo personalizado, su
métrica exterior, dos regímenes, las horas por debajo de 18 y 17,5 °C, el disconfort de largo plazo y las consignas
del ATHB, EnergyPlus 25.1 y el backend de la API, con un script fuera del repositorio):

- con `standard_outputs=True`, `Table` quitaba todas estas salidas;
- sin él, quedaban con su nombre EMS en mayúsculas (`EMS:ATHB_PMV_BLOCK1:ZONE1 [](HOURLY)`), sin valores de bloque
  ni de edificio;
- con valores diarios y `frequency_agg_func='sum'`, sumaba el ATHB_PMV (6,36 en vez de 0,265), el clo y el met; la
  métrica exterior y el régimen ya se promediaban (B1 y B2 los habían añadido a `_AVERAGED_OUTPUTS`).

**Ahora.**

- El módulo nuevo `accim/data/postprocessing/optional_output_columns.py`, como `pmv_index_columns` (sección 7), dice
  qué hace `Table` con ellas: `averaged_outputs()` (la métrica exterior, el régimen y las del ATHB; `Tout_metric` y
  `CustomRegime` pasan aquí desde `_AVERAGED_OUTPUTS`, sin cambiar lo que se promedia), `standard_outputs()`,
  `zone_columns()` (las de las zonas, con la salida exacta, como `pmv_index_columns.zone_columns`; las de
  `HoursBelow_<T>_<zona>` con la temperatura, que no tiene `_`, en minúsculas: `HoursBelow_17p5 (h)`),
  `other_columns()` (`Tout_metric` y las del edificio de C2) y `comfort_hours()`. Los nombres y unidades se comprueban
  frente a los módulos de `accim.sim` que crean las salidas (una prueba).
- Los nombres en `Table`: `Block1:Zone1_CustomRegime`, `Block1:Zone1_HoursBelow_18 (h)`,
  `Block1:Zone1_Hours Above Upper Limit (h)`, `Block1:Zone1_Degree Hours Above Upper Limit (Kh)` (los de los
  indicadores de `Table(long_term_indicators=True)`, D1), `Building_Hours Above Upper Limit (h)` (las sumas del EMS),
  `Block1:Zone1_ATHB_PMV`, `Block1:Zone1_ATHB_clo (clo)`, `Block1:Zone1_ATHB_met (met)` y `Tout_metric (°C)`.
- La métrica exterior de cada zona (`Tout_metric_<zona>`) conserva su nombre EMS, como la temperatura de confort y
  las consignas de cada zona del ACCIS: con `<zona>_Tout_metric (°C)`, el nombre `Tout_metric (°C)` estaría dentro de
  los de las zonas y las figuras lo tomarían con ellos (decisión provisional en `notes/questions.md`).
- Valores de bloque y de edificio (`_add_pmv_index_levels` pasa a llamarse `_add_zone_output_levels` y recibe las
  columnas de los dos módulos): las horas, los grados-hora y las del ATHB; el régimen y la métrica de las zonas, no.
  Las salidas del edificio de C2 son las sumas del EMS de todas las zonas, también de las excluidas.
- `format_table(type_of_table='comfort hours')` toma también las horas por debajo de las temperaturas y por encima y
  por debajo de los límites (no los grados-hora).
- Documentación: la sección 4.7.5 del uso detallado (nueva), y una frase en las secciones de cada salida (4.2.2,
  4.2.3, 4.2.4, 4.2.6 y 4.9.1); la API del módulo.
- Pruebas: `tests/core/test_table_optional_outputs.py` (18: los nombres frente a `accim.sim`; con tres modelos, los
  nombres, que ningún nombre contiene otro, la media o la suma en el tiempo y los valores de bloque y de edificio,
  también con zonas excluidas; `rename_cols=False`; `standard_outputs=True`; la tabla `'comfort hours'`; `time_plot` y
  `wrangled_table`; y una simulación de dos días de enero con EnergyPlus 25.1 y todas las salidas, cuyos valores
  diarios son las medias o sumas del CSV). No cambia ningún IDF ni el código del EMS. Suite completa: 1783 pasan y 2
  omitidas (la prueba con el jar del Future Weather Generator y la de EnergyPlus 26.1, que no están en esta máquina);
  la documentación, con los mismos 59 avisos.

## 23. Los ganchos del ATHB y de la SET y los contadores y salidas del ACCIS (G1, revisión v04)

La revisión v04 (§3.1, hallazgo A4/A6-1) encontró que los ganchos de A4 y A6 solo escribían los actuadores de las
consignas (`AHST_Act_<zona>`, `ACST_Act_<zona>`) después de los programas del ACCIS, de modo que los contadores de
horas (`CountHours_<zona>`, `CountHoursNoApp_<zona>`), los de largo plazo de C2 y las salidas `Adaptive ... Setpoint
Temperature_<zona>` seguían siendo los de las consignas adaptativas que los termostatos ya no seguían. La tarea G1 pide
la opción (a): que el gancho actualice `ACST`, `AHST`, `ACSTnoTol`, `AHSTnoTol` y las redondeadas, y que los
contadores se ejecuten después.

**Antes.** El controlador de la API ejecuta los ganchos `after_programs` después de todos los programas del punto de
llamada; los contadores se ejecutan dentro de `RunACCIS_<zona>`, con las variables de cada zona, justo después de
SetAST y SetASTnoTol; así que, cuando el gancho escribía, las horas ya estaban contadas.

**Ahora.**

- `accim/sim/ems/hook_setpoints.py` (nuevo): el programa `ApplyHookSetpoints_<zona>`, que `RunACCIS_<zona>` ejecuta
  justo después de `run SetAST`: si `HookSetpoints_<zona>` es 1, pone `AHST = HookAHST_<zona>+AHSTtol` y
  `ACST = HookACST_<zona>+ACSTtol` y las redondea (las líneas de ROUNDING), y vuelve a poner la marca a 0;
  `InitHookSetpoints` (con su gestor de llamadas en BeginNewEnvironment) pone las variables a 0 al empezar cada
  entorno; `set_hook_setpoints_code()` añade todo (es idempotente: los ganchos del ATHB y de la SET comparten los
  objetos).
- `accim/sim/comfort_hooks.py`: los dos ganchos tienen `runs_before_programs = True`, se ejecutan antes de los
  programas (con los sensores ya leídos) y dan sus consignas con esas variables, no con los actuadores; si se ejecutan
  después de los programas, paran la simulación con un `RuntimeError`, porque los programas del paso no las tomarían.
- `accim/run/run.py`: `run_ep(hooks=...)` pasa los ganchos con `runs_before_programs` como `before_programs`, y los
  demás como `after_programs`.
- `accim/sim/ems/setpoint_limits.py`: `ApplySetpointLimits_<zona>` se ejecuta después de `ApplyHookSetpoints_<zona>`
  si la zona lo tiene, de modo que el suelo y el techo de B5 acotan también las consignas del gancho (D5), se añadan
  antes o después.
- `accim/utils/verification.py`: la comprobación 4 no comprueba las zonas cuyas consignas pone un gancho.
- Así, todo lo que el ACCIS hace después de SetAST sigue al gancho: la tolerancia, el redondeo, el suelo y el techo,
  las consignas sin tolerancia (las del gancho), los contadores de horas y de largo plazo, los termostatos y las
  salidas de las consignas de cada zona. La temperatura de confort y los límites de aplicabilidad con los que
  `CountHours_<zona>` reparte sus horas siguen siendo los de la norma de confort de la zona.
- Decisión provisional (en `notes/questions.md`): las consignas del gancho son los límites de la banda de confort (las
  consignas sin tolerancia), y los termostatos las reciben con la tolerancia de las consignas de la zona, como las
  adaptativas; por tanto, las consignas de los termostatos de A4 y A6 (aún no publicadas) cambian en la tolerancia
  (0,1 K por defecto); con `setpoint_tolerance=0`, los termostatos reciben las del gancho tal cual.
- Documentación: las secciones 4.9, 4.9.1, 4.9.2 y 4.6.1 del uso detallado y la API del módulo nuevo.
- Pruebas: `tests/core/test_comfort_hooks.py` (23: 5 nuevas y 6 cambiadas): el controlador falso; el reparto de los
  ganchos de `run_ep`; el modelo (los programas y su orden después de SetAST y antes del suelo y el techo, añadidos
  antes o después del gancho); el intérprete de Erl con los programas de una zona (sin gancho, las adaptativas; con
  22/26 °C, los termostatos a 22,1/25,9 °C, las sin tolerancia a 22/26 °C, las redondeadas a 22,1/25,8999 °C y las
  horas contadas con ellas; la marca se usa una vez; el suelo y el techo las acotan); y con EnergyPlus 25.1: las
  consignas sin tolerancia son las de la bisección del ATHB (y las de la tabla de la SET), las de los termostatos las
  de con tolerancia, y las horas ocupadas confortables las de la temperatura operativa dentro de ellas; los dos
  backends dan resultados idénticos sin gancho y con unas consignas constantes dadas por un gancho (API) y por las
  mismas líneas en los programas (EMS), `check_exact=True`. Los archivos de pruebas afectados (límites, verificación,
  golden master, API, largo plazo): 119 pasan; el golden master no cambia.

## 24. La media móvil de ASHRAE 55 de EnergyPlus con un periodo de simulación del 2 al 30 de enero (G2, revisión v04)

La revisión v04 (§3.1, hallazgo E1-1) explicó los 0,14 °C de la tarea P1 encontrada con B5: con un periodo de
simulación que empieza el día D de enero (2 ≤ D ≤ 30), `CalcThermalComfortAdaptiveASH55` de `ThermalComfort.cc`
(EnergyPlus 25.1) lee los días 1 a D − 1 de enero y luego los últimos días de diciembre, de modo que la variable
`avgDryBulbASH` se queda con la media del 31 de diciembre, y el primer `BeginDayFlag` la escribe sobre la media del
día D − 1, donde se queda 30 días. El 1 de enero y a partir del día 31 no pasa nada, y la RMOT no se ve afectada.

**Antes.** `energyplus_running_means` y `compute_setpoints` daban la media de los 30 días anteriores: con
`Seville_Present.epw` desde el 8 de enero, una PMOT 0,142361 °C por encima de la de EnergyPlus todos los días de la
semana, y la comprobación 4 de `verify_accim_simulation` lo daba por discrepancia.

**Ahora.**

- `accim/sim/preview.py` (`_energyplus_daily`): con un comienzo del 2 al 30 de enero, la media del día anterior al
  periodo es la del 31 de diciembre en las ventanas de la PMOT; los docstrings de `energyplus_running_means` y
  `compute_setpoints` lo explican.
- `accim/utils/verification.py`: el docstring dice seis categorías de comprobaciones (no cuatro), y la comprobación 4
  avisa en su resumen si hay un archivo .stat junto al EPW (EnergyPlus toma entonces la PMOT de sus medias mensuales,
  que no se reproducen).
- Documentación: las secciones 4.3.1 y 4.6.1 del uso detallado; las entradas de E1 (también "unos segundos" en vez de
  "un segundo") y E2 del CHANGELOG.
- Pruebas: `tests/core/test_preview.py` (2 nuevas: con un EPW cuyas medias diarias son el número del día, desde el 8
  de enero, la PMOT lleva el 31 de diciembre en lugar del 7 de enero durante sus 30 ventanas, la RMOT no cambia y los
  comienzos del 1 y 31 de enero y del 1 de marzo tampoco; y con EnergyPlus 25.1, del 8 de enero al 20 de febrero, las
  consignas de INT EN16798 y de INT ASHRAE 55 son las de `compute_setpoints` y la RMOT y la PMOT las de
  `energyplus_running_means`, 10,574306 °C el 8 de enero, la cifra de EnergyPlus); `tests/core/test_verification.py`
  (el aviso del .stat y las zonas con ganchos). 44 pasan. No cambia ningún IDF ni el código del EMS.

## 25. La SET en los callbacks de EnergyPlus (método 'bisection'), sus salidas y la documentación de A6 (G3, revisión v04)

La revisión v04 (§3.1 y §3.3, hallazgos A6-1 a A6-4) encontró que la tabla de A6 se apoyaba en que `set_tmp` no puede
calcularse en los callbacks, cuando la revisión lo ejecutó allí con Python 3.12 y numba 0.68.1; que el modelo no pedía
las temperaturas de aire y radiante; que la postura por defecto era de pie; y que faltaba documentar el coste del JIT y
la insensibilidad del SET de ASHRAE 55 a velocidades del aire bajas. El bloque F necesita la SET en los callbacks.

**Lo comprobado.** Con Python 3.14.3, numba 0.68.1, pythermalcomfort 4.8.1 y EnergyPlus 25.1: sin una llamada previa,
la primera llamada de `set_tmp` en un callback detiene el proceso (violación de acceso, -1073741819); con una llamada
antes de `run_simulation` (con números, o con números y un array), funciona; con `NUMBA_DISABLE_JIT=1`,
pythermalcomfort falla (`'function' object has no attribute 'py_func'`); y con la biblioteca de la API de EnergyPlus
ya cargada, la primera llamada detiene el proceso aunque no esté en un callback. El fallo es, pues, la primera llamada
de numba en un proceso que ya ha cargado la biblioteca de la API: por eso el calentamiento de A6 no servía.

**Ahora.**

- `SetSetpointHook(..., position=None, method='table')`: con `method='bisection'`, las consignas se calculan en cada
  paso y la SET de cada zona es la salida `SET_<zona>` (de los sensores `SET_MAT_<zona>`, `SET_MRT_<zona>` y
  `SET_RH_<zona>`); `prepare()` calcula una SET con números y otra con un array de dos valores; `position=None` es
  sentado con 1,2 met o menos y de pie por encima.
- `run_simulation` llama a `prepare()` de los ganchos (`prepare_hooks`) antes de cargar la biblioteca de la API, en el
  proceso de cada simulación.
- `apply_set_setpoints(..., method='table', output_frequencies=None)`: los tres sensores y las salidas de EnergyPlus de
  la temperatura media del aire, la radiante media y la humedad relativa de las zonas (a las frecuencias de las salidas
  del EMS del modelo), y `SET_<zona>` con la bisección; `set_of_results(results, hook)` calcula la SET de cada zona en
  cada fila de los resultados; `Table` la llama `<zona>_SET (°C)`.
- Documentación (docstrings y sección 4.9.2): el fallo de `set_tmp` en este entorno; el coste del JIT (16 s con la
  caché de numba vacía: 13,6 s de importar pythermalcomfort y 2,3 s de la primera SET); que el SET del código de ASHRAE
  55 no cambia con velocidades por debajo de 0,1 m/s, ni de unos 0,16 m/s a 1,1 met y 0,21 m/s a 1,2 met (comprobado en
  `two_nodes_gagge.py`); el efecto de la postura (hasta 0,008 K en calefacción y 0,05 K en refrigeración) y el de la
  ponderación del aire y la radiante (con tr − ta = ±3 K, hasta 0,10 y 0,07 K). Las afirmaciones anteriores (sección 21,
  DEVLOG y decisiones) llevan la corrección.
- Pruebas: `tests/core/test_comfort_hooks.py` (28: 5 nuevas y 3 cambiadas; con EnergyPlus 25.1, dos días por bisección
  con `run_ep` en un proceso nuevo, sin violación de acceso, con las consignas y la SET de los valores que leen los
  sensores, a 1e-6) y `tests/core/test_table_optional_outputs.py`. No cambia el código EMS del ACCIS.

## 26. JPN Aqilah 2025 con el archivo climático y sus consignas estáticas como argumentos (G4, revisión v04)

La revisión v04 (§3.1, §3.3 y §6.2, hallazgos B4-1 y B4-2, veredictos 29 y 30) encontró que la norma 23 lee el RMOT de
EnergyPlus, cuyo primer valor en un periodo de simulación es la suma de la ecuación 19.82 de la Engineering Reference
sin dividir por 1 − α⁷ (un 21 % más baja), de modo que su temperatura de confort queda baja unas tres semanas frente a
su gemelo YAML 101 (`rmot_alpha` iniciado con el archivo climático); y que sus consignas estáticas 20/28 °C eran
literales. El autor decidió: `rmot_alpha` desde el EPW cuando `AddAccis` lo recibe, el RMOT si no (con aviso), y los
argumentos `static_heating_setpoint`/`static_cooling_setpoint` (20,0/28,0, claves EMS `StaticAHST`/`StaticACST`).

**Lo medido** (`compute_setpoints`, Sevilla, categoría 90, modo 3; 23 con RMOT frente a 101): el primer día, de la hora 2
a la 24, 23 queda 0,92 K (1 de enero), 1,47 K (1 de abril) y 1,93 K (1 de julio) por debajo; desde el día 21, como mucho
0,024, 0,024 y 0,028 K. En la primera hora de cada día difieren durante un paso (23 aún lee el RMOT del día anterior y
101 ya ha actualizado su media), hasta 0,10 K en la media horaria (0,1013 K el 2 de mayo desde el 1 de enero). El
criterio de la tarea (< 0,1 K desde el día 21 y > 1 K el día 1) se cumple para el transitorio con los arranques del 1 de
abril y del 1 de julio y las horas 2 a 24 (y todas las horas de los días 21 a 30); así lo comprueba la prueba.

**Ahora.**

- Con el archivo climático de la simulación (`epw` de `AddAccis` o `modify_accis`), las zonas de la norma 23 tienen las
  entradas de `rmot_alpha` (código 2, α 0,8, 30 días) y su código (sus ramas de `SetComfTemp`, `CountHours_<zona>` y
  `SetVST`, y sus subprogramas) lee `Tout_metric` en lugar de RMOT, con los programas de la métrica exterior del modelo
  personalizado, que empiezan con los valores del archivo: sus consignas son las de 101 desde el primer día. Sin él, lee
  RMOT como antes, y `AddAccis` y `modify_accis` avisan. Un modelo cuyos programas ya empiezan con los valores de un
  archivo los conserva para la norma 23 (`modify_accis` sin `epw`, el paramétrico). Funciones nuevas:
  `standard_lines.WEATHER_FILE_METRICS`, `weather_file_definition`, `weather_file_lines`;
  `outdoor_metric.outdoor_metric_needed`, `weather_file_zones`, `set_weather_file_lines`.
- `compute_setpoints(..., outdoor_metric_start='epw')`, por defecto, da las consignas con el archivo, y `'pmot'` las de
  RMOT; `print_setpoint_ems_code(..., epw=...)` imprime el código con el archivo; la comprobación 4 de
  `verify_accim_simulation` compara también `Tout_metric_<zona>` de la norma 23 con el archivo.
- Las consignas estáticas de la norma 23 (modo 0, y fuera de los límites en el modo 1) son las entradas `StaticAHST` y
  `StaticACST` de sus zonas (módulo nuevo `accim.sim.ems.static_setpoints`), con los argumentos `static_heating_setpoint`
  y `static_cooling_setpoint` de `AddAccis` (20,0 y 28,0), `modify_accis` (`None` las conserva), `zone_arguments`,
  `print_setpoint_ems_code` y `compute_setpoints` (`ValueError` si la de calefacción no es menor); los modelos con su
  código las declaran como variables globales del EMS. Las demás normas las ignoran y sus IDF no cambian; los modelos
  con el código de todas las normas (`add_accis_to_idf`: archivos `s01` a `s06` y `s09` del golden master, escritos de
  nuevo) tienen las líneas de la 23 con las entradas y su declaración.
- Paramétrico: los parámetros `static_heating_setpoint` y `static_cooling_setpoint` (`modify_StaticAHST`,
  `modify_StaticACST`, las clases `StaticHeatingSetpoint` y `StaticCoolingSetpoint`); `modify_ComfStand(idf, 23)` da a
  las zonas las consignas que un parámetro no les dio y la media del archivo si el modelo la tiene;
  `drop_invalid_param_combinations` quita las filas con la de calefacción no menor. Interfaz gráfica: los campos de las
  consignas estáticas y el archivo climático con la norma 23.
- Pruebas: `tests/core/test_jpn_aqilah2025.py` (28: con el archivo, la 23 es la 101 en cada paso; el transitorio sin
  él; las consignas estáticas; `AddAccis`, `modify_accis`, `add_accis_to_idf` y el paramétrico; con EnergyPlus 25.1,
  desde el 8 de enero con el archivo, la comprobación 4 sin discrepancias, y los dos backends con resultados idénticos),
  `tests/core/test_comfort_standard_code.py` y `tests/core/test_gui.py`.

## 27. Saneamiento de la revisión v04 (G5)

La tarea G5 de la revisión v04 (§3.2 a §3.5 y §7) reúne los hallazgos menores y las decisiones provisionales que el
autor cambió (veredictos 3, 13, 26 y 28).

**Coeficientes del aPMV (A3-1, A3-2, veredicto 3).** `apply_apmv_setpoints(adaptive_coefficients=<clave>)` da los dos
coeficientes de una entrada del catálogo (`pmv_index.both_adaptive_coefficients`), con `ValueError` si los argumentos
de cada lado no tienen sus valores por defecto, la clave no existe o a la entrada le falta un lado. Una clave en un lado
con el número por defecto en el otro (0,293 o −0,293, sin fuente; `APMV_DEFAULT_COEFFICIENTS`) avisa. Con
`adaptive_coefficient_by='pmv_sign'`, las consignas de refrigeración deben ser ≥ 0 y las de calefacción ≤ 0, también las
de los diccionarios por zona y las de por defecto (`check_pmv_sign_setpoints`, antes de tocar el modelo).

**Suelo y techo (B5-1, B5-2, B5-3, veredicto 13).** `ApplySetpointLimits_<zona>` corre ahora justo después de
`SetASTnoTol`: acota `AHST` y `ACST` (las consignas con tolerancia de los termostatos), redondea de nuevo, fija las
consignas redondeadas al suelo o al techo cuando los alcanzan (el redondeo estricto daba 25,9999 °C con un techo de 26 °C
y 19,11 °C con un suelo de 19,1 °C y precisión 100) y acota también `AHSTnoTol` y `ACSTnoTol`, los límites de la banda
de confort de los contadores (antes la de calefacción quedaba en el suelo menos la tolerancia). Un modelo con el programa
tras `SetAST` (versiones previas de la 1.2.0) lo mueve al reescribir los límites. `AddAccis` y `modify_accis` avisan si
el suelo supera `ACSTaul` o el techo baja de `AHSTall` de la norma de la zona (`warn_crossed_setpoint_limits`, con el
intérprete de Erl sobre `SetInputData_<zona>` y `SetAppLimits`; la lectura literal del veredicto queda en
`notes/questions.md`). La comprobación 5 de `verify_accim_simulation` mira también las consignas sin tolerancia
(`Check5_AHSTfloor_noTol`, `Check5_ACSTceil_noTol`); `compute_setpoints`, `print_setpoint_ems_code` y
`get_setpoint_ems_programs` siguen el nuevo orden. El docstring y la sección 4.2.3 dicen que la consigna de ventilación
sólo sigue al suelo y al techo donde sale de las consignas redondeadas (dentro de los límites suele ser la temperatura
de confort más el offset).

**Métrica exterior (B1-2 y §3.4).** Un EPW sin algún mes da `ValueError` (sus medias mensuales serían `nan`, que Erl
tomaría por una variable). Un único formateador de los números de los programas, `accim.sim.ems.erl.format_number`
(posicional, sin exponente), en `custom_regimes`, `standard_lines`, `outdoor_metric` (con `.0`, como `repr`),
`setpoint_limits` y `ems_code`; los IDF no cambian (golden master). La prueba con EnergyPlus compara además
`rmot_alpha`, `te_ref_nl`, `rmot_7day` y `ndrm` con sus ecuaciones calculadas con pandas desde el EPW (1e-9 °C).

**Normas definidas por sus datos (B3-1 a B3-3, veredictos 26 y 28).** `qat_indraganti2018_hvac.yaml` (102) tiene los
datos de v04 §6.3 (elecciones del autor anotadas en su evidencia) y carga, como la carpeta de ejemplos; el cuaderno
How-to lo lee (ejecutado y exportado de nuevo). El código EMS lista las categorías en orden numérico (las de 101 quedan
como las de la 23). Un offset de refrigeración < 0 o de calefacción > 0 avisa. La documentación dice que el modo 2 no
está definido para categorías distintas de 80 y 90. La discrepancia entre 25,5 °C y la Tabla B.2 (26 °C en la categoría
II de oficinas) queda en `notes/questions.md`.

**Archivos climáticos futuros (E4-1 a E4-3).** Con pyfwg, `morph_epws` da `fwg_add_uhi=False` salvo que
`pyfwg_arguments` lo dé (pyfwg añade la isla de calor por defecto con las versiones 3 y 4 de la herramienta, y Java no);
`fwg_options_ensemble=0` avisa con los dos motores (todos los EPW de los modelos se renombran igual); un `ValueError` de
pyfwg borra las carpetas del proceso como los demás errores.

**Infraestructura y documentación (§3.4, §3.5).** `run_simulations(processes=0)` y `run_ep(processes=0)` ejecutan en el
proceso actual (con el backend EMS, `_run_idfs_in_this_process` con `prepare_run` de eppy; antes 0 eran todos los
procesadores); un número negativo es `ValueError` en `run_simulations`. Las cuatro pruebas de `tests/core` que importan
besos lo piden con `pytest.importorskip` (las demás, en `TODO.md`). Documentación: `activity_level` no es parámetro con
la corrección metabólica del ePMV, las sumas de bloque y de edificio de `Table` de magnitudes no aditivas no tienen
sentido físico, el `BANNER` toma la versión de `__version__` (lista de la publicación) y el comentario de
`_pmv_index_mismatches` sobre la dependencia del texto de `monitor_ePMV_<zona>`.

- Pruebas: `test_setpoint_limits.py` (líneas, redondeo exacto en Erl, consignas sin tolerancia con
  `compute_setpoints`, el movimiento de la línea, los avisos, EnergyPlus 25.1 y los dos backends), `test_comfort_hooks.py`,
  `test_apmv_coefficients.py`, `test_energyplus_api.py`, `test_outdoor_metric.py`, `test_comfort_standard_registry.py`,
  `test_morphing.py`, `test_gui.py`, `test_jpn_aqilah2025.py`.

## 28. El renombrado del suelo y del techo de las consignas (H1, revisión v04)

El autor pidió (decisión 8 del bloque F, v04 §4.5) cambiar `heating_setpoint_floor` y `cooling_setpoint_ceiling`, que
pueden leerse como un suelo físico (suelo radiante), antes de publicar la 1.2.0, porque son API pública.

**Ahora.**

- Argumentos `heating_setpoint_minimum` y `cooling_setpoint_maximum` en `AddAccis`, `modify_accis`, `zone_arguments`,
  `print_setpoint_ems_code`, `get_setpoint_ems_code`, `get_setpoint_ems_programs` y `compute_setpoints`; entradas EMS
  `AHSTmin` y `ACSTmax` (el programa sigue siendo `ApplySetpointLimits_<zona>`); comprobaciones `Check5_AHSTmin`,
  `Check5_ACSTmax` y sus `_noTol` en `verify_accim_simulation`; parámetros `heating_setpoint_minimum` y
  `cooling_setpoint_maximum` del paramétrico, con las clases `HeatingSetpointMinimum` y `CoolingSetpointMaximum` y los
  modificadores `param_accis.modify_AHSTmin` y `modify_ACSTmax`; campos de la interfaz gráfica. Los textos dicen «la
  consigna mínima de calefacción» y «la consigna máxima de refrigeración».
- Alias obsoletos con `DeprecationWarning` («deprecated since accim 1.2.0»): los argumentos antiguos
  (`accim.sim.arguments.DEPRECATED_ARGUMENT_NAMES`, con el decorador `accepts_legacy_kwargs`, al que
  `accim._deprecation` añade el argumento `version`, como a `warn_deprecated`, `rename_legacy_kwargs` y
  `deprecated_alias`), también como claves de `zone_arguments` (`check_zone_arguments`; `ValueError` si una zona da los
  dos nombres); los parámetros (`LEGACY_PARAMETER_NAMES` de `params_dicts`, con la versión en el aviso), las clases
  `HeatingSetpointFloor` y `CoolingSetpointCeiling` y los modificadores `modify_AHSTfloor` y `modify_ACSTceil`. La
  interfaz gráfica lee las sesiones guardadas con los nombres antiguos (`forms.current_names`, y las filas del
  paramétrico). Los modelos hechos con las entradas EMS antiguas (`AHSTfloor`, `ACSTceil`), sólo de versiones de
  desarrollo, deben generarse de nuevo.
- El mensaje de los argumentos antiguos de un `__init__` nombra la clase (`AddAccis()`), no `__init__()`.
- Pruebas: `test_setpoint_limits.py` (los nombres nuevos y los antiguos con sus avisos: código EMS, `compute_setpoints`,
  `AddAccis` con IDF idénticos, `modify_accis`, `zone_arguments`), `test_gui.py` (sesiones antiguas),
  `test_legacy_names.py` y `test_setpoint_limit_parameters.py` (paramétrico). El golden master no cambia (ninguna
  configuración tiene suelo ni techo).

## 29. El SET de EnergyPlus (Pierce) frente al de pythermalcomfort (E-F1, bloque F)

El bloque F (`notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §3 y §5) pide, antes de usar F1 en un artículo, comparar
hora a hora el SET del modelo de dos nodos de Pierce de EnergyPlus con el de `pythermalcomfort.models.set_tmp` (el que
invierte el gancho de la SET) a partir de las mismas salidas, y anotar la diferencia media y la máxima.

**Ahora.**

- `accim.sim.people.add_thermal_comfort_model(building, comfort_model)` añade `'Fanger'`, `'Pierce'` o `'KSU'`
  (`THERMAL_COMFORT_MODELS`) en el primer campo *Thermal Comfort Model n Type* vacío de los objetos People (y de los
  People:Definition de EnergyPlus 26.2), sin tocar los del ACCIS; `PIERCE_SET_OUTPUT` es el nombre de la salida del SET
  de Pierce (comprobado en el `.rdd` de EnergyPlus 25.1 y en la Engineering Reference 25.2, 19.1.4).
- Medido (modelo de ejemplo con el ACCIS, INT EN16798 categoría II modo 3, `vrf_ac`, un año en Sevilla, EnergyPlus 25.1,
  6 pasos por hora; `set_tmp` con la temperatura media del aire, la radiante media y la humedad relativa de la zona, y
  los horarios de actividad, vestimenta y velocidad del aire del People): diferencia (pythermalcomfort − EnergyPlus) de
  las medias horarias de −0,045 K de media, 0,056 K en valor absoluto y 0,180/0,196 K como máximo (zonas 1/2), de pie
  (la postura de EnergyPlus, área radiante 0,72); sentado (la del gancho con 1,2 met o menos), −0,116 K, 0,118/0,117 K
  y 0,324/0,344 K. El área corporal y la presión no cambian el resultado; la diferencia crece con el SET (de −0,01 K
  por debajo de 26 °C a −0,14 K por encima de 30 °C). La tabla está en `notes/decisions.md` y en la sección 4.9.2.
- Pruebas: `tests/core/test_pierce_set.py` (el ayudante; la simulación anual reproduce la tabla con 0,001 K).

## 30. El estándar de confort 24, INT Sun2026 SET (F1, bloque F)

El bloque F (`notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §4 y §6, `notes/PROMPTS_COPILOT_bloque_F_v02.md`) pide el
modelo SET causal de Sun, Brager y Schiavon (2026), Energy and Buildings 370, 118097 (TSV = 0,11·SET − 2,6; banda de
19,1 a 28,2 °C de SET para TSV ±0,5; SET neutro 23,6 °C), como estándar de confort 24, sobre el gancho del SET por
bisección de G3 (v04 §4.6: el gancho generalizado y el estándar 24 como capa fina).

**Antes.** El gancho del SET (A6, G3) tenía metabolismo, vestimenta y velocidad del aire constantes, y resolvía la
temperatura operativa con la radiante media igual a la del aire.

**Ahora.**

- `SetSetpointHook` y `apply_set_setpoints` aceptan `met`, `clo` y `air_speed` None (con `method='bisection'`): el
  gancho los lee en cada paso de los horarios del objeto People de cada zona (sensores `SET_Act_<zone>`, el nivel de
  actividad entre 104,76 W/met = 58,2 W/m² × 1,8 m²; `SET_Clo_<zone>` o, con el modelo dinámico de vestimenta,
  `SET_CloValue_<zone>`, la salida *Zone Thermal Comfort Clothing Value*; `SET_CloMethod_<zone>` con
  CalculationMethodSchedule; `SET_Vel_<zone>`), y `tr_mode`: 'equal_air' (por defecto, como A6) o 'zone' (la
  temperatura del aire con la radiante media de la zona, que se escribe en los termostatos del ACCIS como operativa,
  (aire + radiante)/2, decisión del autor del 10/11/2026).
- `apply_sun2026_setpoints(building, comfort_mode=1, category=80, tsv_limit=None, set_offset=None, tr_mode='zone',
  ...)` devuelve un `Sun2026SetpointHook`: modo 1 'SET band' (el SET de la banda de TSV ±tsv_limit; 0,5 por defecto y
  con las categorías 80 y 90; 0,7 y 1,0 con aviso de extrapolación) o modo 2 'SET neutral +/- offset' (23,6 °C ±
  `set_offset`); bisección entre 10 y 40 °C con tolerancia de 0,05 K; salidas `TSV_causal_<zone>` y
  `HoursInCausalBand_<zone>` además de `SET_<zone>`; el mínimo y el máximo de B5 acotan sus consignas después, y sin
  mínimo avisa una vez por zona si la consigna de calefacción baja de 18 °C; añade el modelo Pierce y su salida.
- El estándar 24 está en el catálogo (`accim.sim.standards`, `HOOK_COMFORT_STANDARDS`) sin código EMS: `AddAccis`,
  `modify_accis`, `print_setpoint_ems_code` y `compute_setpoints` dan un `ValueError` con él, y la interfaz gráfica y
  las preguntas de `AddAccis` no lo ofrecen. El respaldo del backend EMS (bucle Erl de v03 A6a) queda en `TODO.md`
  (P2).
- `Table` nombra las salidas nuevas (`<zone>_TSV_causal`, `<zone>_HoursInCausalBand (h)`).
- Medido (dos semanas del modelo de ejemplo en Sevilla, EnergyPlus 25.1): el SET horario del gancho queda por debajo
  del SET Pierce de EnergyPlus 0,08 K de media en invierno (máximo 0,20 K) y 0,155 K en verano (máximo 0,29 K); de
  pie y alineado con el paso que leen los sensores, 0,01 y 0,08 K (`notes/decisions.md`).
- Decisiones provisionales en `notes/questions.md`: los modos son 1 y 2; los "límites CustAST_ACSTaul/all y
  AHSTaul/all" del encargo son límites de aplicabilidad de la métrica exterior y no se aplican a las consignas; la
  vestimenta del modelo dinámico se lee de su salida.
- Pruebas: `tests/core/test_sun2026_set.py` (18).

## 31. El limitador de la deriva de las consignas (F2, bloque F)

Parkinson, de Dear y Brager (2020), Energy and Buildings 206, 109559: los ocupantes se adaptan a la temperatura
interior media a la que están expuestos (Fig. 6), y los cambios de consigna deben repartirse en días o semanas (§4.3.2).
El bloque F (`notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §4 y §6) pide un limitador opcional.

**Antes.** Las consignas de cada día eran las del estándar de confort, sin límite de su variación.

**Ahora.**

- Argumentos `drift_mode` (None por defecto: sin limitador y sin cambios en los IDF), `max_drift_rate` (0,5 K/día),
  `alpha_indoor` (0,8), `delta_cool` y `delta_heat` (1,0 K) e `initial_T_rm_in` (None) en `AddAccis`, `modify_accis`
  (None los conserva) y `zone_arguments` (`accim.sim.ems.drift_limiter`).
- 'rate': las consignas de cada día quedan a `max_drift_rate` como mucho de las aplicadas al final del día anterior (el
  primer día ocupado sin límite). 'window': las consignas quedan en [T_rm_in − `delta_heat`, T_rm_in + `delta_cool`],
  con T_rm_in(d) = (1 − α)·T_occ_media(d − 1) + α·T_rm_in(d − 1) de la temperatura operativa de las horas ocupadas,
  inactivo hasta un día ocupado completo salvo con `initial_T_rm_in`.
- Las zonas con limitador reciben las entradas `DriftMode`, `MaxDriftRate`, `AlphaIndoor`, `DeltaCool`, `DeltaHeat` (e
  `InitTrmIn`), el programa `ApplyDriftLimiter_<zone>` (tras `SetAST` y el gancho, antes de `SetASTnoTol` y del mínimo y
  máximo de B5; acumuladores Erl `sum_T_occ_<zone>` y `n_occ_<zone>` volcados al cambiar `DayOfYear`, fuera del
  calentamiento, sin `TrendVariable`), `InitDriftLimiter` y las salidas `T_rm_in_<zone>`, `DriftTarget*_<zone>`,
  `DriftApplied*_<zone>` y `DriftLimitedHours_<zone>`.
- `print_setpoint_ems_code` muestra sus programas; `compute_setpoints` da un `ValueError`; `verify_accim_simulation`
  comprueba los objetivos del limitador. Parámetros del paramétrico (`drift_mode` con los códigos 0, 1 y 2...), campos
  de la interfaz gráfica y nombres en `Table`.
- Con EnergyPlus 25.1, los dos backends dan resultados idénticos y T_rm_in coincide con su cálculo en pandas.
- Decisiones provisionales en `notes/questions.md`: la consigna aplicada del día anterior es la de su último paso; los
  días sin horas ocupadas no cambian T_rm_in; el código 0 del parámetro `drift_mode` lo desactiva.
- Pruebas: `tests/core/test_drift_limiter.py` (11) y `tests/parametric_and_optimisation/test_drift_parameters.py` (2).

## 32. Los indicadores de la adaptación al clima interior (F3, bloque F)

La propuesta del bloque F (`notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §4 F3) pide medir las consignas de todos los
modelos en los mismos términos: horas dentro de la banda causal del SET, sobreenfriamiento, neutralidad por exposición
(Parkinson, de Dear y Brager, 2020, Fig. 6) y, por la decisión sobre A6 (v04 §6.8), el efecto de enfriamiento de la
velocidad del aire como indicador.

**Antes.** `Table` descartaba con `standard_outputs=True` las salidas del modelo Pierce y del efecto de enfriamiento, y
sin ello las sumaba en el tiempo; no había indicadores de la banda causal, del sobreenfriamiento ni de Tn_exp.

**Ahora.**

- Módulo nuevo `accim.data.postprocessing.indoor_adaptation`: `causal_band_hours` (horas ocupadas con el SET dentro de
  la banda de TSV ±0,5 de Sun, Brager y Schiavon, 2026, por encima y por debajo), `overcooling_hours` (horas ocupadas
  de la temporada de refrigeración por debajo de 22 °C o de una consigna de calefacción de referencia),
  `indoor_running_mean` (T_rm_in con la definición y el arranque del limitador de F2), `exposure_neutral_temperature`
  (Tn_exp = 1,06 + 0,951·T_rm_in, y los coeficientes MM y NV) y `exposure_hours` (horas con abs(To − Tn_exp) > 2,5 K,
  umbral inferido por la propuesta), y `table_indicators`.
- `Table(indoor_adaptation_indicators=True)`: atributo `indoor_adaptation_indicators` con una fila por simulación y los
  indicadores de cada zona y del edificio; casilla en la interfaz gráfica.
- `accim.sim.people.add_thermal_comfort_outputs`: añade los modelos Fanger, Pierce y CoolingEffectASH55 a los objetos
  People y pide sus salidas por instancia de ocupantes; `add_thermal_comfort_model` acepta CoolingEffectASH55 si el IDD
  del modelo lo tiene (el de EnergyPlus 9.4 no).
- `Table` promedia esas salidas, las conserva con `standard_outputs=True`, les da valores de bloque y edificio y las
  llama `<zone>_SET_Pierce (°C)`, `<zone>_SET_Pierce_PMV`, `<zone>_CoolingEffect (°C)`, `<zone>_CoolingEffect_PMV` y
  `<zone>_CoolingEffect_PPD` (ningún nombre contiene otro); la tabla 'comfort hours' incluye `HoursInCausalBand (h)`.
- Documentación: sección 4.7.6 (también el diseño del estudio de validación, con las funciones de accim de cada caso).
- Decisiones provisionales en `notes/questions.md`: el SET de los indicadores es el de EnergyPlus; el sobreenfriamiento
  se cuenta en la temporada de refrigeración del ACCIS con un único umbral; T_rm_in se calcula de las filas de la tabla
  y la banda de Tn_exp es de 2,5 K por defecto; el caso (i) del estudio.
- Pruebas: `tests/core/test_indoor_adaptation.py` (20, también con EnergyPlus 25.1).

## 33. T0 de te_ref_nl, del día completo (H2)

Van der Linden et al. (2006) definen Ti con la máxima y la mínima del día completo; el EMS tomaba para T0 las de las
horas del día transcurridas, y Te,ref derivaba dentro del día (hallazgo B1-1, veredicto #8).

**Antes.** `set OutdoorMidRange = (OutdoorMax+OutdoorMin)/2` de las horas cerradas del día (o la temperatura exterior
del paso antes de cerrar la primera hora).

**Ahora.**

- Con el EPW (`epw` de `AddAccis` o `modify_accis`) y alguna zona con `te_ref_nl`: el `Schedule:File`
  `ACCIS Outdoor Mid Range`, con un CSV `<epw>_outdoor_mid_range.csv` en la carpeta del modelo (ruta absoluta en el
  objeto) con la media de la máxima y la mínima del día de cada hora del EPW, y el sensor `OutdoorMidRangeToday` de su
  *Schedule Value*: `set OutdoorMidRange = OutdoorMidRangeToday`. EnergyPlus 25.1 da el valor del día desde su primer
  paso, así que Te,ref es constante en cada día.
- Sin el EPW: `set OutdoorMidRange = Tmid_1` (la del día anterior), con aviso. Los programas que empiezan con los
  valores de un EPW y no leen el sensor se escriben de nuevo (empezando con PMOT) si una zona pasa a `te_ref_nl` sin él.
- Módulo nuevo `accim.sim.schedule_files` (también para H6). `compute_setpoints`, `print_setpoint_ems_code` y
  `verify_accim_simulation` siguen la definición nueva; los dos backends dan los mismos resultados.
- Los IDF con el código de la métrica exterior cambian en la rama de `te_ref_nl` (sus resultados con otras métricas no);
  el golden master no tiene ninguno.
- Pruebas: `tests/core/test_outdoor_metric.py` (la prueba de la ATG con la definición nueva, el código EMS, AddAccis,
  modify_accis, EnergyPlus con los dos backends) y `tests/core/test_schedule_files.py`.

## 34. El rango constante del disconfort de largo plazo, el método C y `Table` por pasos de tiempo (H3)

Tarea H3 de la revisión v04 (hallazgos C2-1 y D1-1; decisión 5 de su §6 y veredicto #20).

**Antes.** Los contadores de largo plazo del ACCIS (C2) comparaban la temperatura operativa con las consignas sin la
tolerancia (`AHSTnoTol` y `ACSTnoTol`): miden cuánto falla el control en mantener su banda, que con el modo de confort
3, las consignas estáticas, el modelo personalizado o el mínimo y el máximo no es la de una norma, y dos modelos con
normas distintas no se comparan con ellas. El método C (horas ponderadas por el PPD) no se contaba. En D1,
`ppd_weighted_hours` dejaba dentro del rango un PMV igual al límite superior. `Table` con
`source_frequency='timestep'` y `standard_outputs=True` descartaba todas las salidas (buscaba `Timestep` en los
nombres de las columnas, que EnergyPlus escribe `(TimeStep)`), y al agrupar por horas tomaba los pasos de 00:10 a 00:50
por la hora anterior.

**Ahora.**

- `long_term_range` (en `AddAccis`, `add_accis_to_idf`, `set_long_term_discomfort_code` y las clases del
  paramétrico), con `report_long_term_discomfort=True`: `None` (por defecto, como antes) o `('en16798', categoría)` /
  `('en16798', categoría, tipo de edificio)`, el mínimo de calefacción y el máximo de refrigeración de la tabla B.2 de
  EN 16798-1:2019 (`accim.constants.EN16798_TABLE_B2`); en las categorías III y IV el tipo de edificio es obligatorio
  (sus mínimos difieren; provisional en `notes/questions.md`). Los programas `CountLongTermDiscomfort_<zona>` comparan
  con esos números (`long_term_limits`, `zone_lines(zona, límites)`); `model_long_term_limits` los lee de los
  programas y la comprobación 6 de `verify_accim_simulation` los usa. La GUI tiene la lista de los rangos de la tabla
  B.2 bajo la casilla del disconfort de largo plazo.
- El método C en las consignas basadas en el PMV (`report_ppd_weighted_hours=True` en `apply_apmv_setpoints`,
  `apply_epmv_setpoints`, `apply_pmv_setpoints` y `apply_pmv_index_setpoints`): el programa
  `count_ppd_weighted_hours_<zona>`, tras los contadores de horas de la zona, y la salida sumada
  `PPD Weighted Hours_<zona>`: en cada paso ocupado, PPD(PMV)/PPD(PMVlímite) (fórmula (5) de ISO 7730:2025, en Erl
  con `@Exp` y variables locales, sin un menos tras `*`) si el PMV del paso anterior está en el límite superior o por
  encima, o por debajo del inferior, por la duración del paso. Los límites son las consignas del índice sin
  tolerancias en la escala del PMV, con la inversa del índice con la que los termostatos reciben las suyas
  (`ppd_weighted_hours_lines`, `PPD_WEIGHTED_HOURS_OUTPUTS`, `zone_outputs(..., ppd_weighted_hours=True)`;
  provisional en `notes/questions.md`). Sin el argumento, los IDF no cambian. El reductor `ppd_weighted_hours` del
  paramétrico la lee; en el paramétrico, `report_long_term_discomfort=True` con `'apmv setpoints'` y
  `'epmv setpoints'` la añade (antes no hacía nada con ellos) y `long_term_range` da un `ValueError`. `Table` la llama
  `<zona>_PPD Weighted Hours (h)`; la comprobación 3 de `verify_accim_simulation`, `Check3_PpdWeightedHours`; la GUI
  tiene su casilla en la pestaña de las consignas basadas en el PMV.
- `ppd_weighted_hours` de D1: rango semiabierto, PMVlímite,inferior ≤ PMV < PMVlímite,superior (veredicto #20).
- `Table` compara la frecuencia de las columnas sin mayúsculas, da a cada hora los pasos que terminan en ella (los de
  00:10 a 01:00 son la hora 00:00–01:00), comprueba la agregación con los pasos de cada hora y, con
  `frequency='timestep'`, solo resta una hora a los pasos que terminan una hora. La sección 4.7.4 explica por qué sus
  indicadores no son los contadores del EMS (la temperatura del paso anterior, por paso).
- Páginas de la API de `accim.sim.ems.long_term_discomfort` y `accim.sim.schedule_files`, que faltaban.
- Pruebas: `tests/core/test_long_term_discomfort_counters.py` (los límites, el Erl frente a D1, los modelos, AddAccis y
  EnergyPlus con los dos backends y la comprobación 6), `tests/core/test_ppd_weighted_hours.py` (nueva: el Erl frente a
  D1 con los tres índices y sus opciones, los modelos, EnergyPlus con los dos backends y la comprobación 3),
  `tests/core/test_long_term_discomfort.py` (el método C semiabierto y `Table` por pasos),
  `tests/core/test_table_pmv_index.py`, `tests/core/test_gui.py` y
  `tests/parametric_and_optimisation/test_objectives.py`.

## 35. La saturación, las frecuencias y los rangos del gancho del ATHB (H4)

Tarea H4 de la revisión v04 (hallazgos A4-1 a A4-3 y el de las pruebas de §3.4).

**Antes.** Las consignas del ATHB fuera de `temperature_range` (10–30 °C) eran sus límites sin que nada lo dijera;
`apply_athb_setpoints(output_frequencies=('hourly',))` no seguía las frecuencias del modelo; `met = 0` se aceptaba; la
relación entre el nivel de actividad de los People (W/persona) y `met`, y que `air_speed` es la velocidad relativa, no
estaban documentadas; la prueba con EnergyPlus solo comprobaba −3 ≤ ATHB_PMV ≤ 3.

**Ahora.**

- `AthbSetpointHook`: la salida sumada `ATHB_saturated_<zona>` (la duración del paso si una consigna está en un límite
  del rango; el método `saturated`), las horas fuera de los días de calentamiento (`saturated_hours`) y los métodos
  `prepare()` (las pone a cero) y `finish()` (avisa de ellas), que `run_simulation` llama antes y después de cada
  simulación (`accim.sim.energyplus_api.finish_hooks`, nueva). En los procesos de `run_ep`, el aviso va a su consola y
  las salidas guardan las horas.
- `apply_athb_setpoints(output_frequencies=None)`: por defecto, las frecuencias de las salidas EMS del modelo, como los
  ganchos de la SET (cambia los IDF que se preparaban con el valor por defecto anterior, `('hourly',)`, si el modelo
  tiene otras).
- `met` > 0 (`ValueError`); avisos fuera de 0,8–4 met (`accim.constants.PMV_MET_RANGE`, nueva) y por encima de 1 m/s
  (ISO 7730:2025, §4).
- `Table`: `<zona>_ATHB_saturated (h)`, sumada, con valores de bloque y de edificio, fuera de la tabla de horas de
  confort.
- Documentación (4.9.1, 4.7.5 y docstrings): 1 met = 58,2 W/m² × 1,8 m² ≈ 104,8 W/persona (la superficie corporal de
  EnergyPlus, Input Output Reference, campo *Activity Level Schedule Name* de `People`) y la velocidad relativa,
  v + 0,3·(met − 1) por encima de 1 met (`pythermalcomfort.utilities.v_relative`).
- Pruebas: `tests/core/test_comfort_hooks.py` (la saturación con un controlador falso, el aviso, `prepare`, los avisos
  de met y velocidad, las frecuencias por defecto; con EnergyPlus 25.1, la afirmación acotada: el ATHB_PMV a 0,25 o
  menos de la consigna de refrigeración en al menos el 95 % de los pasos ocupados con la batería de frío encendida, el
  ATHB_PMV frente al de las salidas del paso anterior, y las horas saturadas con un rango hasta 27,5 °C) y
  `tests/core/test_table_optional_outputs.py`.

## 36. La métrica exterior de cada régimen y los regímenes de las normas de confort definidas por sus datos (H5)

Tarea H5 de la revisión v04 (decisiones 1 y 4 de su §6; hallazgos B2-1 y B2-2).

**Antes.** `CustomRegime(outdoor_metric=...)` daba un `ValueError` salvo con `None`: todos los regímenes usaban la
métrica exterior de la zona. Una norma de confort definida por sus datos tenía un solo régimen `'always'` (un
`ValueError` con varios). La documentación no decía que `CustomRegime_<zona>` horario es un promedio ni que las
condiciones `'hvac_off'`/`'hvac_on'` pueden alternar de un paso al siguiente.

**Ahora (métrica de cada régimen, B2).**

- `CustomRegime` tiene `outdoor_metric`, `alpha` y `days` (`None`: los de la zona; `alpha` y `days` necesitan
  `outdoor_metric`) y la propiedad `metric_spec`. Las condiciones comparan la métrica de la zona; la temperatura de
  confort, las consignas, la aplicabilidad y los contadores del régimen usan la suya.
- `SetOutdoorMetric_<zona>` calcula en cada paso la métrica de cada régimen con una propia,
  `ToutRegime_<régimen>_<zona>` (con su media móvil de EN 16798-1, `RMOTr_<régimen>_<zona>`, si tiene su propio alfa,
  que empieza con el EPW como la de la zona). La rama del régimen en `SelectCustomRegime_<zona>` fija las entradas de
  su métrica (`CustAST_metric`, y `CustAST_alpha`/`CustAST_days` si se dan) y `Tout_metric`; tras la cadena,
  `Tout_metric_<zona>` es la métrica del régimen del paso. `parse_regime_program` lee estas líneas con validación
  estricta.
- Los modelos con estos regímenes tienen el código EMS de la métrica exterior aunque las zonas tengan `'pmot'`; sus
  programas se conservan mientras calculan las métricas de los regímenes de cada zona y se reescriben si cambian (sin
  `epw`, empezando con PMOT y con aviso si empezaban con un EPW). `'monthly_mean'` necesita `epw` (`ValueError`
  temprano en `AddAccis`). Una zona que `modify_accis` pasa a otra norma pierde sus regímenes si alguno tiene métrica
  propia (cambiaría el `Tout_metric` que leen otras normas); si no, los conserva, como antes.
- `print_setpoint_ems_code`, `get_setpoint_ems_programs`, `compute_setpoints`, `verify_accim_simulation` (comprobación
  4), el paramétrico (los regímenes conservan su métrica) y la GUI (`outdoor_metric=rmot_alpha alpha=0.7` tras los
  coeficientes de un régimen) los admiten. Los IDF sin estos regímenes no cambian (golden master).
- Documentación (4.2.4 y el módulo `accim.sim.ems.custom_regimes`): B2-2, `CustomRegime_<zona>` promediado en una hora
  no es entero cuando el régimen cambia dentro de ella (solo la frecuencia de paso da el régimen de cada paso); B2-1,
  `'hvac_off'`/`'hvac_on'` leen el HVAC del paso anterior y el régimen que eligen cambia las consignas que deciden si
  el HVAC funciona, así que los regímenes pueden alternar (no hay tiempo mínimo en un régimen).

**Ahora (varios regímenes de una norma de confort, B3).**

- Clave `regimes` de los YAML, en lugar de `comfort_temperature` y `applicability` (`ValueError` con ambas): una lista
  de regímenes con los campos de `CustomRegime` (los ocho coeficientes, obligatorios; `condition`, `outdoor_metric`,
  `alpha` y `days`, opcionales; las condiciones con valor son listas, `[metric_below, 10]`), en su orden de prioridad.
  El último debe ser `'always'` (la norma no tiene otros coeficientes cuando ninguna condición se cumple) y
  `'hvac_off'`/`'hvac_on'` son solo del modelo personalizado (`ValueError`). Una temperatura de confort y una
  aplicabilidad son un único régimen `'always'`, cuyo código EMS no cambia.
- Con varios regímenes, o un régimen con métrica propia (`accim.sim.ems.standard_lines.uses_regimes`), el código EMS
  de la norma es el del modelo personalizado: sus ramas leen las entradas de este (`Tout_metric*m+n`,
  `CustAST_ACSTaul`..., y los desplazamientos de cada categoría más `CustAST_ACSToffset`/`CustAST_AHSToffset`), sus
  zonas reciben `SelectCustomRegime_<zona>` con sus regímenes y la salida `CustomRegime_<zona>`, y su métrica es
  `Tout_metric` (el modelo tiene el código EMS de la métrica también con `'pmot'` y `'rmot'`).
- Sus zonas reciben sus regímenes sea cual sea `custom_regimes` (`custom_regimes.standard_regimes`;
  `set_custom_regimes` los escribe) y los pierden cuando `modify_accis` o `param_accis.modify_ComfStand` les da otra
  norma (`set_standard_regimes`, nueva); `param_accis.modify_custom_regime` solo cambia los del modelo personalizado.
- `print_setpoint_ems_code` imprime los regímenes y su programa; `compute_setpoints` lo ejecuta (las consignas son las
  del modelo personalizado con los mismos regímenes); la comprobación 4 de `verify_accim_simulation` pasa
  `custom_regimes` solo en las zonas del modelo personalizado.
- Documentación: 4.2.5 (la clave `regimes`, con un ejemplo) y 4.2.4.

**Pruebas.** `tests/core/test_regime_metrics.py` (nuevo: las líneas y su lectura, las métricas de los regímenes, un
régimen `'always'` con métrica propia igual a la zona con esa métrica para las 7 métricas, las condiciones con la
métrica de la zona, `AddAccis`/`modify_accis`, los programas conservados con el EPW, y con EnergyPlus 25.1 la
comprobación 4 sin discrepancias y ambos backends idénticos); `tests/core/test_standard_regimes.py` (nuevo: el YAML con
regímenes y sus errores, las líneas EMS, `compute_setpoints` igual al del modelo personalizado con los mismos
regímenes, `AddAccis`/`modify_accis`, y con EnergyPlus 25.1 la comprobación 4 sin discrepancias y ambos backends
idénticos); `tests/core/test_custom_regimes.py`, `tests/core/test_comfort_standard_registry.py`,
`tests/core/test_gui.py` y `tests/parametric_and_optimisation/test_registered_comfort_standards.py`.

## 37. La vestimenta en función de la temperatura exterior (H6)

Tarea H6 de la revisión v04 (A5, decisión de su §6).

**Antes.** `set_pmv_input_parameters` aceptaba para `clothing_insulation` un número, un diccionario por estación o
`'dynamic_ashrae55'`; la vestimenta en función de la temperatura exterior (`callable(rmot) -> clo`) estaba bloqueada.
`read_epw_dry_bulb` (E1) leía los EPW como UTF-8, y el `Seville.epw` de los archivos de ejemplo, cuya cabecera tiene
caracteres en otra codificación, paraba `outdoor_metrics` y `compute_setpoints` con un `UnicodeDecodeError`.

**Ahora.**

- `clothing_insulation` puede ser una función: recibe una `pandas.Series` con los valores horarios de una columna de
  `accim.sim.preview.outdoor_metrics(epw)` (`clothing_outdoor_metric`, `'RMOT'` por defecto, la media móvil de
  EN 16798-1 con α = 0,8; las demás en `CLOTHING_OUTDOOR_METRICS`) y devuelve la vestimenta de cada hora. accim la
  escribe en un CSV en la carpeta del modelo (con el nombre de la schedule, del EPW y 8 caracteres del SHA-1 de los
  valores) que lee un `Schedule:File` `Sch_Clo_<people>` (`accim.sim.schedule_files`), en lugar del
  `Schedule:Compact`; un número o un diccionario vuelven a escribir el `Schedule:Compact` y quitan el `Schedule:File`.
- `clothing_insulation_values(función, epw, outdoor_metric)` da los valores sin modelo; `ValueError` (antes de cambiar
  el modelo) sin `epw`, con una función para otro parámetro, con valores negativos o no numéricos o sin un valor por
  hora; avisos fuera de 0–2 clo (ISO 7730:2025) y por encima de 1,5 clo (ASHRAE 55-2020).
- `read_epw_dry_bulb` lee los EPW como Latin-1 (cuyos bytes son todos caracteres; los registros son ASCII).
- Documentación (4.8): la función, su temperatura exterior y su archivo, y que EnergyPlus 25.1 informa de *Zone Thermal
  Comfort Clothing Value* solo con los métodos `DynamicClothingModelASHRAE55` y `CalculationMethodSchedule` (0 con
  `ClothingInsulationSchedule`, cuyo PMV usa la schedule igualmente: la salida *Schedule Value* de `Sch_Clo_<people>`
  da la vestimenta).
- Pruebas: `tests/core/test_pmv_input_parameters.py` (la función de RMOT y de `Tout`, el archivo y sus campos, la
  sustitución entre función, número y diccionario, los valores por zona, los errores sin cambiar el modelo, los avisos;
  con EnergyPlus 25.1, la *Schedule Value* y la vestimenta del método `CalculationMethodSchedule` iguales a la función
  hora a hora en una semana de enero y otra de julio, con el horario de verano del modelo) y
  `tests/core/test_preview.py` (un EPW con la cabecera en Latin-1).

## 38. El aviso del mínimo y el máximo de las consignas, con las consignas del modelo de confort (S1, decisión 19)

La revisión de Claude Science del 11/11/2026 (`notes/TRASPASO_ClaudeScience_2026-11-11_v01.md` §2.2) encontró que el
veredicto 13 de la v04, que G5 aplicó al pie de la letra, comparaba el mínimo de calefacción y el máximo de refrigeración
con `ACSTaul` y `AHSTall`, que son límites de aplicabilidad de la métrica exterior (10 y 30 °C en INT EN16798), no
consignas: el aviso solo saltaba con valores extremos, mientras que las consignas pueden cruzarse con valores corrientes
(un mínimo de 24 °C por encima de una consigna de refrigeración de 23,5 °C en invierno). La decisión 19 elige la opción
(ii) de la pregunta: comparar con las consignas del modelo de confort de cada zona con el archivo climático.

**Antes.** `warn_crossed_setpoint_limits(idf)` ejecutaba `SetInputData_<zona>` y `SetAppLimits` con el intérprete de
Erl y avisaba si el mínimo superaba `ACSTaul` o el máximo bajaba de `AHSTall`.

**Ahora.**

- `accim.sim.ems.setpoint_limits.warn_crossed_setpoint_limits(idf, epw=None)`: sin `epw`, no avisa (las consignas de la
  mayoría de los modelos de confort dependen de la temperatura exterior). Con él, calcula para cada zona con mínimo o
  máximo las consignas de su modelo de confort con `accim.sim.preview.compute_setpoints` y los argumentos de la zona
  (los de su `SetInputData_<zona>` sin el mínimo ni el máximo, con la función de la comprobación 4 de
  `verify_accim_simulation`, y los regímenes de su `SelectCustomRegime_<zona>` en el modelo personalizado), por pasos de
  tiempo, con los pasos por hora del modelo, desde el primer día de su primer `RunPeriod` hasta el último (o hasta el
  final del año si el periodo sigue en el siguiente), y con la métrica exterior del modelo personalizado empezando como
  empiezan sus programas. Compara las consignas de los termostatos (`ACST`/`AHST`, con tolerancia y redondeadas): un
  aviso por zona si el mínimo es mayor o igual que la consigna de refrigeración en algún paso, o el máximo menor o igual
  que la de calefacción, con el límite, la consigna extrema, el número de días con cruce y el primero. El primer paso del
  periodo lee medias móviles 0, como en EnergyPlus, así que cuenta (en el modo 3 de INT EN16798, la consigna de
  refrigeración de una media por debajo de los límites).
- Se dejan fuera, con un mensaje de depuración del logger del módulo (el primer uso de `logging` en accim), las zonas
  cuyas consignas da un gancho de la API, las que tienen el limitador de la deriva, las que `compute_setpoints` rechaza
  (las condiciones `'hvac_off'`/`'hvac_on'`, un EPW que no es de 365 días...) y los modelos sin `RunPeriod` o sin
  `Timestep`.
- `AddAccis` (cada IDF de salida) y `modify_accis` le pasan su `epw`; el `ValueError` de un mínimo no menor que el máximo
  se mantiene. Los IDF no cambian.
- Documentación: docstrings del módulo, de `AddAccis` y de `modify_accis`, y la sección 4.2.3 del uso detallado. Las
  elecciones de detalle (qué consignas, qué días, cuándo compara `modify_accis`) están en `notes/questions.md`.
- Pruebas (`tests/core/test_setpoint_limits.py`, 4 nuevas en lugar de la del aviso literal): sin cruce y sin EPW, sin
  aviso (y el modelo no cambia); con un mínimo de 24,5 °C y un máximo de 25,5 °C en Sevilla (INT EN16798, categoría I,
  modo 3), un aviso por zona con los números que da un cálculo por días con pandas; solo el mínimo de una zona; el
  periodo de junio a agosto del modelo (el mínimo de 24 °C solo cruza en su primer paso); las zonas con gancho y con
  limitador, y el modelo sin `RunPeriod`, con sus mensajes de depuración; y `AddAccis` con y sin EPW, con los mismos IDF
  de salida.

## 39. Las consignas estáticas del YAML de Qatar (S2, decisión 20)

La revisión de Claude Science del 11/11/2026 (`notes/TRASPASO_ClaudeScience_2026-11-11_v01.md` §2.2) encontró que la v04
(§6.3) daba al YAML de Qatar las consignas estáticas 20 y 25,5 °C citando la tabla B.2 de EN 16798-1 (oficinas,
categoría II), cuyos valores son 20 y 26 °C (`accim.constants.EN16798_TABLE_B2`); 25,5 °C es la consigna de
refrigeración de la categoría I. G5 aplicó los números de la v04 y dejó la discrepancia en `notes/questions.md`.

**Ahora.**

- `qat_indraganti2018_hvac.yaml` (las dos copias: la de `comfort_standards` y la del cuaderno How-to del registro):
  `static_setpoints: {heating: 20.0, cooling: 26.0}`, con el comentario y la evidencia corregidos. Afecta a los modos de
  confort 0 y 1 de la norma 102 (los que usan las consignas estáticas).
- `tests/core/test_comfort_standard_registry.py`: las consignas estáticas son (20,0, 26,0) y las de la tabla B.2 de las
  oficinas de la categoría II.
- Documentación: la sección 4.2.5 del uso detallado y la entrada del CHANGELOG del registro; el cuaderno How-to
  `using_comfort_standard_registry` (su texto, y ejecutado y exportado de nuevo, con la evidencia de Qatar actualizada).

## 40. La referencia del modo 'rate' del limitador de la deriva (S3, decisión 13)

La decisión 6 del autor (bloque F) dice que, en el modo `'rate'`, «el estado es la consigna aplicada del día anterior».
F2 tomó la del último paso del día anterior (decisión provisional). La decisión 13 la cambia por la media de las
consignas aplicadas en los pasos ocupados del día anterior: es la misma con consignas constantes en el día (las del
ACCIS) y representa mejor las de un gancho, que cambian dentro del día (el SET del estándar 24 con la humedad y la
temperatura radiante de la zona). Los días sin pasos ocupados conservan la referencia del último día ocupado, como
T_rm_in (decisión 14).

**Antes.** `ApplyDriftLimiter_<zona>` guardaba en cada paso la consigna aplicada (`DriftLastAHST_<zona>`,
`DriftLastACST_<zona>`) y, al cambiar `DayOfYear`, la copiaba en la referencia (`DriftRefAHST_<zona>`,
`DriftRefACST_<zona>`), también tras los días sin ocupantes.

**Ahora.**

- `accim.sim.ems.drift_limiter.program_lines`: en los pasos ocupados (`Occ_count_<zona>` > 0, fuera del calentamiento),
  tras los límites, suma las consignas aplicadas en `DriftSumAHST_<zona>` y `DriftSumACST_<zona>` (con el mismo
  contador `n_occ_<zona>` que la temperatura operativa); al cambiar `DayOfYear`, si el día tuvo pasos ocupados, la
  referencia es su media (si no, se conserva) y los acumuladores vuelven a 0. Las variables `DriftLast*` desaparecen
  (`_STATE`, y por tanto `InitDriftLimiter`). Los modelos de versiones de desarrollo con el programa anterior lo
  reciben nuevo cuando se escribe de nuevo el código del limitador (`set_drift_limiter_code`).
- Comprobado: con consignas constantes en los pasos ocupados de cada día, la media es la consigna del final del día,
  así que los resultados no cambian (el test del escalón de 5 K en 10 días sigue igual; en EnergyPlus, la consigna del
  ACCIS es constante en los pasos ocupados de cada día de la oficina de ejemplo y su media es la del último paso).
  Cambian tras los días sin ocupantes: la referencia es la del último día ocupado (el test del día sin ocupantes se ha
  ajustado a la decisión 14).
- Documentación: el docstring del módulo y de `AddAccis`, la sección 4.2.7 del uso detallado y el CHANGELOG.
- Pruebas (`tests/core/test_drift_limiter.py`): con el intérprete de Erl, un gancho cuyas consignas suben 0,25 K por
  hora (la referencia es la media de las horas ocupadas, 23,125 °C, no la del último paso, 25,75 °C); con EnergyPlus
  25.1, del lunes 1 al martes 9 de abril, las mismas consignas dadas por un gancho de Python (backend de la API) y por
  las líneas equivalentes al principio de `RunACCIS_<zona>` (backend EMS): resultados idénticos (`check_exact`), la
  regla de la media comprobada día a día con pandas (también el fin de semana sin ocupantes) y el límite activo; y la
  prueba de los dos backends del limitador comprueba la nueva referencia.

## 41. Los indicadores de la banda causal con el SET de pythermalcomfort (S4, decisión 9, provisional)

El texto de Sun, Brager y Schiavon (2026) no dice qué implementación del SET usaron (pregunta para Ruiji Sun). La
decisión 9, provisional, mantiene el SET del modelo Pierce de EnergyPlus en los indicadores de F3 y pide añadir,
detrás de un argumento desactivado por defecto, los mismos indicadores con el SET de pythermalcomfort (`set_tmp`, con
`set_of_results` de G3 y las entradas que comparó E-F1), porque E-F1 midió diferencias del orden de lo que mueve las
horas cerca de los bordes de la banda de 19,1 a 28,2 °C.

**Antes.** `table_indicators` daba los indicadores de la banda causal solo con el SET del modelo Pierce.

**Ahora.**

- `accim.data.postprocessing.indoor_adaptation.table_indicators(..., pythermalcomfort_set=None)`: con un diccionario
  de las entradas de los ocupantes (`met`, `clo`, `air_speed` y, opcional, `position`, por defecto la postura de los
  ganchos: sentado con 1,2 met o menos) o un gancho del SET con ellas, añade `<zona>_Mean SET_pythermalcomfort (°C)`,
  `<zona>_Mean TSV_causal_pythermalcomfort`, `<zona>_Hours In Causal Band_pythermalcomfort (h)`, `... Above ...`,
  `... Below ...` y `(%)` tras los indicadores de cada zona, y los del edificio tras los suyos
  (`PYTHERMALCOMFORT_SET_INDICATORS`). Las demás columnas no cambian; sin el argumento, la salida es la misma.
- El SET es el de `set_of_results` de las salidas *Zone Mean Air Temperature*, *Zone Mean Radiant Temperature* y *Zone
  Air Relative Humidity* de cada zona (con su nombre en la tabla como clave) en cada fila del CSV de cada simulación
  (la columna `Source` con `.csv`, en la carpeta actual), promediado en las filas del CSV de cada fila de la tabla (los
  pasos de cada hora, como `Table` promedia el SET de Pierce; la hora de cada fila como la da `Table`: la de la
  etiqueta de EnergyPlus, menos 1 en las que acaban una hora). Las zonas sin esas salidas dan NaN, con un aviso; un
  CSV que no está, un `ValueError`.
- Las entradas de los ocupantes son constantes (como en `set_of_results`); E-F1 usó las de los horarios de los objetos
  People en cada paso, así que con una vestimenta estacional o dinámica los dos SET no tienen las mismas entradas
  (documentado; la opción de leerlas de los horarios queda en `notes/questions.md`, con el resto de las elecciones de
  diseño).
- Documentación: el docstring del módulo y de `table_indicators`, la sección 4.7.6 del uso detallado y el CHANGELOG.
- Pruebas (`tests/core/test_indoor_adaptation.py`, con un SET de prueba que depende de todas sus entradas, porque numba
  no carga en el servidor): las columnas nuevas y su orden, las demás iguales, los valores de cada zona y del edificio
  desde las fórmulas, el gancho como entrada, la postura y `tsv_limit`; una tabla horaria y otra de pasos de un CSV de
  dos pasos por hora; los errores y el aviso; con la simulación de EnergyPlus 25.1 del test de los indicadores, los
  valores de cada hora del CSV real; y una prueba con pythermalcomfort, que se salta sin él.

## 42. Las notas de las decisiones aceptadas 1, 7, 16 y 22 (S5)

Los veredictos del 11 de noviembre aceptaron estas decisiones con una instrucción; ninguna cambia el código de accim.

- **Decisión 1 (H6).** La sección 4.8 del uso detallado tiene un ejemplo de función de la vestimenta con la columna
  `'Tout'` (`clothing_outdoor_metric='Tout'`) para los modelos de la temperatura exterior de las 6:00: el de ASHRAE
  55-2020, figura 5-1 (1,00 clo por debajo de −5 °C; 0,818 − 0,0364·ta6 de −5 a 5 °C;
  10^(−0,1635 − 0,0066·ta6), la ecuación 4 de Schiavon y Lee, 2013, de 5 a 26 °C; 0,46 clo desde 26 °C). La serie
  tiene las 24 horas de cada día en orden y la sexta acaba a las 6:00, así que la función da a cada día la vestimenta
  de su temperatura de las 6:00 (de 0,47 a 0,89 clo con `Seville_Present.epw`). Prueba nueva en
  `tests/core/test_pmv_input_parameters.py`: los valores de la propuesta A5 en −10, 0, 10, 20 y 30 °C, la hora de las
  6:00 por su fecha y el rango de la documentación.
- **Decisión 7 (H2).** Los objetos `Schedule:File` de accim (T0 de `'te_ref_nl'`, `ACCIS Outdoor Mid Range`; y la
  vestimenta de una función, `Sch_Clo_<people>`, H6) tienen la ruta absoluta de su CSV: un IDF simulado en otro
  ordenador, o tras mover su carpeta, no lo encuentra, y EnergyPlus 25.1 se detiene antes de simular con el error
  grave `Schedule:File="...", File Name: "..." not found` (comprobado el 11 de noviembre). Documentado en las
  secciones 4.2.2 y 4.8 y en el CHANGELOG; el modo relativo es una entrada P2 de `TODO.md`.
- **Decisión 16 (F1).** Los modos 0 y 3 del estándar 24 ya daban un `ValueError` claro, que nombra los modos 1 y 2:
  prueba nueva en `tests/core/test_sun2026_set.py` con `sun2026_set_setpoints`, `Sun2026SetpointHook` y
  `apply_sun2026_setpoints` (0, 3, '0' y 0.0; el modelo no cambia).
- **Decisión 22 (G4).** En el primer paso de cada día, el EMS lee las medias móviles de EnergyPlus del día anterior,
  así que las consignas de ese paso llevan un día de retraso; afecta al estándar 23 sin el EPW y también al 1 (RMOT)
  y, menos, a los de PMOT. Medido con `compute_setpoints` y `Seville_Present.epw` desde el 1 de enero: la temperatura
  de confort del primer paso de cada día es exactamente la del día anterior, hasta 0,44 K (1) y 0,51 K (23) distinta de
  la del resto del día (el 2 de mayo; 0,12 y 0,13 K de media desde el día 9) y hasta 0,13 K con PMOT (2). Documentado en
  la sección del estándar 23 (donde se describe la prueba de 23 frente a 101), en la de `compute_setpoints` y en el
  CHANGELOG.

## 43. Correcciones de la autoauditoría de la sesión 2

La autoauditoría de la sesión 2 (`notes/attachments/autoauditoria_sesion2_v1.2.0.json`, hallazgos A1–A26) se corrige
según el §7 de `notes/COPILOT_SIGUIENTE_SESION.md`: cada hallazgo de tipo bug o científico con un arreglo sin decisión
del autor, en su commit, con una prueba que falla antes y pasa después; los de diseño, prueba, documentación o menores,
en grupos si el arreglo es pequeño; el resto, en `notes/questions.md` o `TODO.md`.

### A7. Las horas saturadas del gancho del ATHB, solo las del periodo de simulación

**Antes.** `AthbSetpointHook` sumaba las horas con una consigna en un límite de `temperature_range`
(`saturated_hours`, y el aviso de `finish()`) «fuera de los días de calentamiento» con `controller.get('WarmupFlag')`;
pero el controlador del backend de la API solo actualiza las variables integradas que leen los programas EMS del
modelo, y ningún programa de un modelo del ACCIS sin la métrica exterior del modelo personalizado ni el limitador de
la deriva lee `WarmupFlag`: la variable era `None` y se sumaban también los días de calentamiento y los periodos de
dimensionado (los días de diseño).

**Ahora.** `accim.sim.comfort_hooks._in_run_period(controller)` lo pregunta a la API de EnergyPlus (`kind_of_sim`,
3 en los periodos de simulación del archivo climático, y `warmup_flag`); con un controlador sin la API (las pruebas),
`WarmupFlag`. Las salidas `ATHB_saturated_<zona>` no cambian (son de cada paso).

- Pruebas (`tests/core/test_comfort_hooks.py`): una unitaria con un controlador cuya API dice el tipo de simulación y
  el calentamiento, sin la variable `WarmupFlag` (como el controlador real), que falla sin el arreglo (contaba el
  calentamiento) y pasa con él; y otra con EnergyPlus 25.1 y el controlador real (dos días de julio del modelo de
  ejemplo): cuentan exactamente los 288 pasos del periodo de simulación, y quedan fuera los días de diseño y los de
  calentamiento.
- Documentación: el docstring de la clase, la sección 4.9.1 y la entrada del ATHB del CHANGELOG.

### A3. El gancho del SET con la vestimenta dinámica añade el modelo Pierce

**Antes.** `apply_set_setpoints(..., clo=None, method='bisection')` en un modelo cuyos objetos People usan la
vestimenta dinámica (`DynamicClothingModelASHRAE55`, o `CalculationMethodSchedule`) añadía los sensores
`SET_CloValue_<zona>` de la salida *Zone Thermal Comfort Clothing Value*, que EnergyPlus solo da para los objetos
People con el modelo Fanger, Pierce o KSU; los modelos del ACCIS con consignas de temperatura solo tienen
AdaptiveASH55 y AdaptiveCEN15251, así que EnergyPlus se detenía antes de simular (en los dos backends).
`apply_sun2026_setpoints` ya añadía el modelo Pierce.

**Ahora.** Con `clo=None` y la vestimenta dinámica en alguna zona, `apply_set_setpoints` añade el modelo Pierce a los
objetos People (`add_thermal_comfort_model`, que comprueba antes de cambiar nada) salvo si todos tienen ya Fanger,
Pierce o KSU (`_needs_comfort_model`, con los objetos People:Definition de EnergyPlus 26.2); comprueba antes los
horarios que el modelo Pierce necesita (`_people_inputs(..., pierce=True)`: eficiencia y velocidad del aire). Los
modelos que ya funcionaban no cambian.

- Pruebas (`tests/core/test_sun2026_set.py`): los objetos People reciben Pierce con la vestimenta dinámica, no si ya
  tienen Fanger ni con la vestimenta dada, y el error sin el horario de eficiencia (sin cambiar el modelo); y el modelo
  preparado corre en EnergyPlus 25.1 sin el gancho (backend EMS, un día de julio). Las dos fallan sin el arreglo
  (EnergyPlus terminaba con un error fatal) y pasan con él.
- Documentación: el docstring de `apply_set_setpoints`, la sección 4.9.2 y la entrada del SET del CHANGELOG.

### A12. La temporada de refrigeración de los indicadores de la adaptación interior que cruza el fin de año

**Antes.** `table_indicators` tomaba la temporada de refrigeración como `(día >= inicio) & (día < fin)`, así que una
temporada que sigue en el año siguiente (inicio después del fin, como el ACCIS admite para el hemisferio sur) no tenía
ningún día, y las horas de sobreenfriamiento eran 0 (y su porcentaje NaN). Además, `Table` usa siempre 1 de mayo a 30
de septiembre, sin que la documentación lo dijera.

**Ahora.** `_cooling_season` sigue las líneas del ACCIS (`COOLING_SEASON_LINES`): la unión si el inicio es posterior
al fin, ningún día si son iguales. La sección 4.7.6 y el docstring dicen que `Table` usa los valores por defecto y que
`table_indicators` toma los de las simulaciones. Prueba en `test_the_arguments_of_the_indicators` (del 27 de octubre al
1 de mayo, o al 30 de abril, y una temporada vacía), que falla sin el arreglo (0 h) y pasa con él.

### A13. La fuente de los 22 °C del sobreenfriamiento

**Antes.** El docstring del módulo de los indicadores de la adaptación interior, `OVERCOOLING_TEMPERATURE`,
`overcooling_hours` y la sección 4.7.6 atribuían el umbral de 22 °C a Parkinson, Schiavon, de Dear y Brager (2021),
*Overcooling of offices...*, Scientific Reports 11, como la propuesta del bloque F; ese artículo estudia el
sobreenfriamiento pero no da ningún umbral de temperatura.

**Ahora.** Citan Parkinson, de Dear y Brager (2020), Energy and Buildings 206, 109559, sección 4.3.2: la consigna
habitual de verano de las oficinas climatizadas, «current summertime practices (~22 °C)» (comprobado en el texto de
ambos artículos de la biblioteca). El valor sigue siendo una decisión de diseño de la propuesta; nota en la decisión
de F3 de `notes/decisions.md`. Solo cambia la documentación (sin prueba: es una cita).

### A9. La ventana del limitador de la deriva, no más estrecha que el doble de la tolerancia

**Antes.** Con `drift_mode='window'`, donde las dos consignas llegan a los límites de la ventana (T_rm_in − `delta_heat`
y T_rm_in + `delta_cool`), los termostatos las reciben con la tolerancia (la de calefacción subida y la de
refrigeración bajada), así que con `delta_heat + delta_cool` menor que el doble de la tolerancia se cruzaban (la de
calefacción por encima de la de refrigeración); se aceptaba sin error ni aviso (también en la GUI y en el módulo
paramétrico).

**Ahora.** `accim.sim.ems.drift_limiter.check_window_width` da un `ValueError` en ese caso: `AddAccis` lo comprueba con
la mayor tolerancia de los IDF de salida (y la de cada zona de `zone_arguments`), y `modify_accis` con la tolerancia
que tendrá cada zona y sus deltas (los dados o los que tiene), antes de cambiar nada; los planes del módulo paramétrico
(`drop_invalid_param_combinations`) quitan esas filas. El cruce cuando toda la banda queda fuera de la ventana es
el hallazgo A8 (diseño, en `notes/questions.md`).

- Pruebas: `test_the_window_cannot_be_narrower_than_twice_the_tolerance` (`tests/core/test_drift_limiter.py`: la
  función, `modify_accis` con su tolerancia, con la de una zona y con una tolerancia mayor después, sin cambiar el
  modelo, y `AddAccis` con la mayor tolerancia de la serie y con una zona) y
  `test_the_plans_drop_the_windows_narrower_than_twice_the_tolerance` (el plan paramétrico, también con `ASTtol`); fallan
  sin el arreglo y pasan con él.
- Documentación: la sección 4.2.7, la entrada del limitador del CHANGELOG y el docstring de
  `drop_invalid_param_combinations`.

### Grupo de documentación: A14, A16, A17, A18, A20, A22, A24 y A26

Correcciones pequeñas de la documentación, sin cambios del código (un commit):

- **A14.** El docstring de `indoor_running_mean` decía que, por pasos, T_occ_mean es la media del EMS del limitador; es
  la del EMS salvo un paso (el EMS lee la temperatura operativa del paso anterior): con la temperatura desplazada una
  fila, la función da la T_rm_in del EMS (la auditoría lo midió: diferencia ≤ 1,1e-14 K).
- **A16.** El CHANGELOG y la sección 4.9.1 decían que el ATHB_PMV estaba «dentro de 0,25» de la consigna de
  refrigeración; la prueba comprueba una cota superior (como mucho 0,25 por encima, en el 95 % de los pasos ocupados con
  la batería de frío encendida): ahora lo dicen así.
- **A17.** La firma de `apply_athb_setpoints` del CHANGELOG decía `output_frequencies=('hourly',)`; es `None` desde H4.
- **A18.** El YAML de Qatar (las dos copias) decía que el artículo no da la α de su media móvil y tomaba 0,8 de
  EN 16798-1 como elección; el artículo la da (ecuación 4: «we used the value of 0.8 in this analysis», comprobado en
  su texto): el comentario, la evidencia (`alpha: "0.8, that of the article (its equation 4)"`), la cita completa
  (Energy and Buildings 159, 201-212, doi:10.1016/j.enbuild.2017.10.087), la sección 4.2.5, el texto del cuaderno
  How-to del registro (ejecutado y exportado de nuevo con `docs/prepare_howto_notebooks.py`, 63 s, 0 problemas) y el
  CHANGELOG. El valor no cambia.
- **A20.** El docstring de `format_number` decía que todos los módulos lo usan; las entradas de `SetInputData_<zona>` se
  escriben con `str(valor)` (con exponente en algunos números, `5e-05`), que EnergyPlus lee igual: comprobado con
  EnergyPlus 25.1 (un programa con `set TestExpA = 5e-05*100000` dio 5 y `-1E-05*100000+2.5e+1`, 24).
- **A22 y A26.** Con los IDD de EnergyPlus 9.4 y 9.6, los `Schedule:File` no tienen el campo *Adjust Schedule for
  Daylight Savings*, y EnergyPlus los desplaza una hora durante el horario de verano: el T0 de `'te_ref_nl'` de la
  última hora de cada día es el del día siguiente, y la vestimenta de una función, la de la hora siguiente. Documentado
  en el docstring de `accim.sim.schedule_files`, las secciones 4.2.2 y 4.8 y el CHANGELOG (las opciones de un aviso o de
  desplazar el CSV quedan en `TODO.md`).
- **A24.** La sección 4.2.1 decía que los modelos de `add_accis_to_idf` tienen el código de todos los estándares (para
  editar el estándar de una zona); una zona que pasa al 23 editando su programa necesita también `StaticAHST` y
  `StaticACST` (si no, EnergyPlus se detiene): documentado; el arreglo del código choca con la decisión de G4 (solo las
  zonas del 23 tienen esas entradas, y las salidas de las demás no cambian) y queda en `notes/questions.md`.

### Grupo de argumentos: A11 y A23

- **A11.** `AddAccis` ignoraba en silencio `max_drift_rate`, `alpha_indoor`, `delta_cool`, `delta_heat` e
  `initial_T_rm_in` (distintos de sus valores por defecto, o en `zone_arguments`) cuando ninguna zona tiene
  `drift_mode`, mientras `modify_accis` da un `ValueError`. Ahora avisa (`_warn_unused_drift_arguments`; un aviso y no
  un error, para que los IDF de salida no cambien). Prueba: el aviso con un argumento general y otro de una zona, el IDF
  sin limitador, y ningún aviso con `drift_mode` ni con los valores por defecto.
- **A23.** `drop_invalid_param_combinations` no traducía los nombres del desarrollo de 1.2.0
  (`heating_setpoint_floor`, `cooling_setpoint_ceiling`), así que con ellos se saltaba la regla del mínimo y el máximo
  (H1 dice que los nombres antiguos siguen funcionando). Ahora los toma, y las columnas del plan no cambian. Prueba en
  `tests/parametric_and_optimisation/test_setpoint_limit_parameters.py`.
- Las dos pruebas fallan sin los arreglos y pasan con ellos.

### Grupo de los ganchos: A5 y A6

- **A5.** Cuando el gancho del SET no calcula el SET de una zona en un paso (sin el valor de un sensor, con una
  actividad o una vestimenta dinámica de 0, o sin la temperatura del aire), no actualizaba `HoursInCausalBand_<zona>`,
  una salida sumada, que repetía así las horas del último paso con SET aunque la zona estuviera desocupada. Ahora
  `SetSetpointHook` llama a `_skipped` en esos casos, y `Sun2026SetpointHook` pone esa salida a 0; `SET_<zona>` y
  `TSV_causal_<zona>` (promediadas) conservan su último valor (documentado en 4.9.3). Prueba con un controlador
  simulado y un SET de prueba (numba no carga en el servidor), que falla sin el arreglo.
- **A6.** No había prueba de que `run_simulation` llame a `prepare()` de los ganchos antes de cargar la biblioteca de
  la API de EnergyPlus (el orden que necesita el gancho del SET por bisección): prueba nueva que sustituye
  `load_energyplus_api` y comprueba el orden (`prepare` de los ganchos de antes y de después de los programas, y luego
  la carga). El código ya lo hacía.

### A21. El nombre del CSV de T0 de `'te_ref_nl'`, con un hash de sus valores

**Antes.** El CSV del `Schedule:File` de T0 se llamaba `<nombre del EPW>_outdoor_mid_range.csv`, en la carpeta del
modelo, y `write_schedule_file` lo reescribe si su contenido cambia: dos archivos climáticos con el mismo nombre en
carpetas distintas (el presente y 2050, por ejemplo) usados por modelos de la misma carpeta se sobrescribían, y los
modelos escritos antes leían sin aviso el T0 del otro archivo.

**Ahora.** `accim.sim.ems.outdoor_metric.mid_range_file_name(epw, values=None)`:
`<nombre del EPW>_outdoor_mid_range_<hash>.csv`, con 8 caracteres del SHA-1 de los valores, como los CSV de la
vestimenta de una función (H6, decisión 1). `MID_RANGE_FILE_SUFFIX` es ahora `'_outdoor_mid_range'`. Prueba nueva:
dos EPW llamados `Seville.epw` en dos carpetas dan dos nombres, y dos modelos de la misma carpeta leen cada uno los
valores de su archivo; las pruebas de H2 usan el nombre nuevo. Documentado en la sección 4.2.2 y el CHANGELOG.

## 44. Los estándares de confort 9 y 10 leen las medias de sus modelos (decisión del 12/11/2026)

Los estándares 9 y 10, IND IMAC R 7DRM y 30DRM, son los modelos A y B de Rawal et al. (2022), Building and Environment
219, 109187 (§4.4 y fig. 15): Tneut = 0,39·Tout-7DRM + 18,42 y Tneut = 0,42·Tout-30DRM + 17,60, con las medias simples
de la temperatura exterior de los 7 y de los 30 días anteriores (el artículo las distingue de sus versiones
ponderadas), aplicables de 5,5 a 33 °C, con bandas de ±2,15 K (90 %) y ±3,6 K (80 %). La revisión de Claude Science del
11/11/2026 encontró sus medias cambiadas, y las decisiones del 12/11/2026 (`notes/decisions.md`) las corrigen en la
1.2.0.

**Antes.**

- El 9 (7DRM) leía `PMOT`, la media simple de 30 días de EnergyPlus.
- Las consignas, los contadores de horas y la consigna de ventilación del 10 (30DRM) leían `RMOT`, la media exponencial
  de CEN 15251 de EnergyPlus (α = 0,8), mientras su temperatura de confort leía `PMOT`.
- En el modo de confort 1 del 9, fuera de los límites de aplicabilidad, la consigna de calefacción era la recta del
  código indio más 2,72 o 1,5 K (los valores de la de refrigeración), así que las dos consignas coincidían salvo por
  las tolerancias.

**Ahora.**

- El 10 lee `PMOT` en todo: `SETPOINT_LINES[(10, 1..3)]`, `COUNT_HOURS` (su condición es `if ComfStand == 1`) y
  `SET_VST` (`elseif ComfStand == 1`).
- El 9 lee la media aritmética de las medias diarias de los 7 días anteriores. EnergyPlus no la calcula, así que la
  calcula el EMS con el código de la métrica exterior del modelo personalizado (B1): `'ndrm'` con 7 días, en
  `Tout_metric`. `accim.sim.ems.standard_lines` tiene `BUILT_IN_METRICS = {9: ('ndrm', 0.8, 7)}`, `built_in_metric()`,
  `own_metric_inputs()` (las entradas `CustAST_metric = 5`, `CustAST_alpha = 0.8` y `CustAST_days = 7` de las zonas del
  9, o las de un estándar del registro) y `left_metric_inputs()`; `outdoor_metric_standards()` incluye el 9. Sus líneas
  (`SET_COMF_TEMP`, `SETPOINT_LINES[(9, 1..3)]` y sus ramas de `CountHours` y `SetVST` en `BUILT_IN_BRANCHES[9]`) leen
  `Tout_metric`; las consignas estáticas (la recta 0,078·T + 23,25 de los modos 0 y 1) siguen con `PMOT`, como en el 7,
  el 8 y el 10.
- Las zonas del 9 tienen siempre el código de la métrica exterior: lo ponen `AddAccis`, `modify_accis`
  (`input_values`, `uses_outdoor_metric`, `_set_built_in_metric_inputs` en `set_outdoor_metric_code`) y el parámetro
  `comfort_standard` del módulo paramétrico (`modify_ComfStand`). Con el archivo climático (`epw`), la media empieza el
  primer día del periodo con los 7 días anteriores del archivo; sin él, con `PMOT`, con el aviso de las métricas que
  calcula el EMS (que ahora nombra el 9). Los argumentos `custom_outdoor_metric`, `custom_alpha` y `custom_days` no la
  cambian.
- Una zona que deja el 9 por un estándar sin métrica propia vuelve a `'pmot'` (salvo que la llamada le dé otra
  métrica), para que el modelo personalizado no herede la media de 7 días, y el modelo pierde el código de la métrica
  exterior si ninguna zona lo necesita.
- El signo de la consigna de calefacción del modo 1 del 9 fuera de los límites: menos 2,72 o 1,5 K.
- `compute_setpoints` (la columna `Tout_metric` y `attrs['metric'] == 'ndrm'` para el 9), `print_setpoint_ems_code`
  (los programas de la métrica exterior del 9 y un comentario con su métrica), `verify_accim_simulation` (la
  comprobación 4, con `Check4_Tout_metric` en el 9) y la tabla de temperaturas de `Table` (la columna
  `Tout_metric (°C)` para el 9 en los modos 1 a 3, y la media de ASHRAE 55 para el 10).
- Los modelos de versiones anteriores de accim (un programa `SetInputData`) conservan su código del 9 y del 10; los
  anteriores a la 0.8, que reciben los subprogramas de esta versión, los reciben con `PMOT` en lugar de `Tout_metric`.

**Limitación documentada.** En un modelo sin el código de la métrica exterior (los de `add_accis_to_idf`, que tienen
el código de todos los estándares, o los IDF de salida de otros estándares), una zona cuyo estándar se cambia al 9
editando su programa `SetInputData_<zona>` detiene EnergyPlus («Variable = 'TOUT_METRIC' used in expression has not been
initialized») en lugar de leer otra media; `modify_accis` añade ese código.

**Migración.** Los resultados del 9 y del 10 cambian: con `Seville_Present.epw` y un año, la media de 7 días se aparta
de `PMOT` hasta 5,2 K (1,6 K de media), y `PMOT` de `RMOT` hasta 4,1 K desde el día 22 (1,5 K de media en el año), así
que sus temperaturas de confort cambian hasta 2,0 K y 1,7 K (0,6 K de media en los dos). Los resultados publicados con
accim 1.1.0 o anteriores se reproducen con esas versiones.

**IDF de salida y golden master.** Cambian a propósito: los IDF del 9 (el código de la métrica exterior y
`Tout_metric`) y del 10 (`PMOT`), en `b01` (16 de 200 archivos) y `b03`; una línea del programa `SetVST` de todos los
modelos en modo mixto (`elseif ComfStand == 1 || ComfStand == 10` pasa a `elseif ComfStand == 1`; `b02`, `b03`, `b05`,
`b07` a `b10`, `b12`, `b13`, `b15` a `b17` y `b22`); y los modelos con el código de todos los estándares (`s01` a `s06`
y `s09`). Comprobado línea a línea antes de reescribir los archivos: no cambia ninguna otra línea.

**Pruebas.** `tests/core/test_imac_r.py` (las líneas, `compute_setpoints` frente a la media de 7 días del archivo
climático desde tres fechas de inicio, el inicio con `PMOT`, el signo, `AddAccis` y `modify_accis`, y EnergyPlus 25.1:
la comprobación 4 sin discrepancias con y sin el archivo climático, y los dos backends con resultados idénticos);
`tests/core/test_comfort_standard_code.py` da `Tout_metric` a sus programas, y `tests/core/test_table_columns.py` y
`tests/core/test_comfort_standard_registry.py` siguen las cadenas nuevas.

## 45. El mínimo y el máximo de las consignas llegan al termostato con la tolerancia (A19, con S1)

El hallazgo A19 de la autoauditoría del 11/11/2026: donde el mínimo de calefacción o el máximo de refrigeración
limitan, el termostato recibía el propio límite (AHST = AHSTnoTol = AHSTmin), de modo que la tolerancia desaparecía
justo ahí, al contrario que en el resto de consignas del ACCIS y en las de los ganchos. Con el termostato en el límite
de la banda de confort, la temperatura operativa se asienta sobre él, y los contadores de horas, el disconfort de largo
plazo y `report_hours_below` cuentan como disconfort los decimales del control. Decidido el 12/11/2026
(`notes/decisions.md`): opción (ii).

**Ahora.**

- `limit_program_lines` (`accim.sim.ems.setpoint_limits`): `ApplySetpointLimits_<zona>` acota `AHST` con
  `AHSTmin+AHSTtol` y `ACST` con `ACSTmax+ACSTtol` (`ACSTtol` es la tolerancia con signo menos), redondea, deja esos
  valores exactos donde limitan, y acota `AHSTnoTol` y `ACSTnoTol` con los límites, como antes. Con 20 y 26 °C y la
  tolerancia por defecto (0,1 K), el termostato calienta a 20,1 °C y enfría a 25,9 °C donde los límites acotan, y la
  banda de confort es de 20 a 26 °C. Con `setpoint_tolerance=0` nada cambia, ni en los IDF sin límites.
- `check_setpoint_limits(minimum, maximum, where='', setpoint_tolerance=None)`: con la tolerancia, el máximo tiene que
  estar al menos dos tolerancias por encima del mínimo (si no, las consignas de los termostatos sobre los dos límites
  se cruzan): `ValueError`. Lo comprueban `AddAccis` (con la mayor tolerancia de sus IDF de salida, o la de la zona en
  `zone_arguments`), `modify_accis` (en cada llamada, también con los límites que las zonas conservan),
  `print_setpoint_ems_code` y los parámetros del módulo paramétrico (con la tolerancia de cada zona).
- `thermostat_limits(minimum, maximum, heating_tolerance, cooling_tolerance)`: las consignas del termostato sobre los
  límites. El aviso de S1 (`warn_crossed_setpoint_limits`) compara esas consignas con las del modelo de confort, y su
  mensaje las nombra («24,5 °C, 24,6 °C in its thermostat with the tolerance»); sin tolerancia, el mensaje es el de
  antes.
- `verify_accim_simulation`, comprobación 5: las consignas de los termostatos frente al mínimo más la tolerancia y el
  máximo menos ella (`Check5_AHSTmin`, `Check5_ACSTmax`), y las de sin tolerancia frente a los límites
  (`Check5_AHSTmin_noTol`, `Check5_ACSTmax_noTol`).
- `compute_setpoints` y `print_setpoint_ems_code` siguen el programa (la leyenda del código lo explica).

**Pruebas.** `tests/core/test_setpoint_limits.py`: las líneas del programa; el intérprete de Erl con tolerancias de 0,
0,1 y 0,25 K (también una consigna entre el límite y el límite más la tolerancia); `compute_setpoints` con y sin
tolerancia; el `ValueError` de las dos tolerancias en `check_setpoint_limits`, `AddAccis`, `modify_accis`, el código
EMS y el módulo paramétrico; el aviso con un mínimo que solo cruza por la tolerancia (23,95 °C frente a 23,9999 °C); y
EnergyPlus 25.1: en una semana de invierno y otra de verano, los termostatos están exactamente en 20,1 y 25,9 °C donde
los límites acotan, las comprobaciones 4 y 5 no dan discrepancias y los dos backends dan resultados idénticos.
`tests/core/test_comfort_hooks.py` y `tests/core/test_sun2026_set.py`: las consignas de un gancho acotadas por el
mínimo llegan al termostato con la tolerancia.

**Medición de F1 repetida.** La semana de invierno de la prueba del estándar 24 (8–14 de enero, con un mínimo de
18 °C en una zona) cambia porque ese termostato calienta ahora a 18,1 °C: la mayor diferencia horaria entre el SET del
gancho y el de EnergyPlus en esa zona pasa de 0,191 a 0,187 K, y la otra zona está dentro de la banda causal 58,2 de
sus 60 horas ocupadas (antes, 56,3). Comprobado con el commit anterior en un árbol de trabajo temporal; la semana de
verano no cambia. Actualizados `MEASURED` de `tests/core/test_sun2026_set.py` y la sección 4.9.3.

## 46. Las consignas estáticas del estándar 23 en todas las zonas de los modelos con su código (A24)

El hallazgo A24 de la autoauditoría del 11/11/2026: en los modelos con el código EMS de todos los estándares de
confort (`add_accis_to_idf`), una zona cuyo estándar se cambiaba al 23 (JPN Aqilah 2025) editando
`set ComfStand = 23` en su programa `SetInputData_<zona>` detenía EnergyPlus en el calentamiento («Variable =
'STATICACST' used in expression has not been initialized»), porque solo las zonas del 23 tenían las entradas
`StaticAHST` y `StaticACST` (decisión de G4). Decidido el 12/11/2026 (`notes/decisions.md`): opción (ii).

**Ahora.**

- `accim.sim.ems.static_setpoints.set_static_setpoint_inputs(idf, enabled=True)`: da a todas las zonas del modelo las
  dos entradas que les falten, con sus valores por defecto (20,0 y 28,0 °C), en el sitio que les corresponde en el
  orden de `INPUT_VARIABLES` (antes de las del mínimo y el máximo, del limitador de la deriva y del factor de
  apertura); sin `enabled`, las quita de las zonas cuyo estándar no las usa.
- `set_static_setpoint_variables(idf)` (que ya llamaban `add_accis_to_idf`, al añadir las variables globales, y
  `set_comfort_standard_code`, y por tanto `AddAccis`, `modify_accis` y el módulo paramétrico) la llama: con el código
  del 23 (sus subprogramas `SetAST_CS23_<trozo>`), todas las zonas tienen las entradas; sin él, ni variables globales
  ni entradas.
- Las zonas de otros estándares las ignoran. Los IDF de salida de `AddAccis` sin el código del 23 no cambian; en los
  que tienen una zona del 23 (con `zone_arguments`), las demás zonas reciben los valores por defecto.

**Golden master.** Cambian solo `s01` a `s06` y `s09` (los modelos de las funciones en memoria, con el código de todos
los estándares): dos líneas más en cada `SetInputData_<zona>`, comprobado línea a línea antes de reescribirlos.

**Pruebas.** `tests/core/test_jpn_aqilah2025.py`: un modelo de `add_accis_to_idf` con una zona cambiada a mano al 23
(solo `ComfStand`, `CAT` y `ComfMod`) se simula con EnergyPlus 25.1 y sus consignas son 20 y 28 °C (falla con el
código anterior, comprobado en un árbol de trabajo temporal del commit previo); todas las zonas de un IDF de `AddAccis`
con una zona del 23 tienen las entradas, y los IDF sin su código, ninguna; un modelo que pierde el código del 23 las
pierde. `tests/core/test_zone_arguments.py` y `tests/core/test_modifyaccis_setast.py` esperan las dos líneas nuevas.
Documentación: la sección 4.2.1 ya no avisa de este fallo.

## 47. E-F1 medida otra vez: el SET de EnergyPlus (Pierce) y el de pythermalcomfort según el nivel de actividad (A1 y A2)

Los hallazgos A1 y A2 de la autoauditoría del 11/11/2026: el modelo de Pierce de EnergyPlus convierte el nivel de
actividad con 1,8258 m² (accim, con 1,8 m²), y su código no tiene el término de la actividad en el coeficiente
convectivo del ambiente real, que sí tienen su Engineering Reference y pythermalcomfort; así que la medición de E-F1,
hecha con los 110,7 W/persona del modelo de ejemplo, mezclaba una diferencia de entradas con la del modelo y solo valía
cerca de 1 met. Decidido el 12/11/2026 (`notes/decisions.md`): medirla otra vez con las dos conversiones y a 1,1 y
1,2 met; los ganchos conservan los 1,8 m².

**El código de accim no cambia** (solo comentarios y docstrings: `accim.constants.PMV_BODY_SURFACE_AREA`,
`accim.sim.comfort_hooks.MET_ACTIVITY_LEVEL` y `accim.data.postprocessing.indoor_adaptation`, que decían que EnergyPlus
usa 1,8 m² en todos sus modelos de confort, o daban las diferencias de E-F1 sin el nivel de actividad).

**La medición** (modelo de ejemplo con el ACCIS, un año en Sevilla, EnergyPlus 25.1, 6 pasos por hora, 0,137 m/s, 1,0
clo en invierno y 0,5 clo en verano; medias horarias del SET de pythermalcomfort 4.8.1 menos el de EnergyPlus; media
del año y, entre paréntesis, máximo en valor absoluto de las dos zonas). Columnas: (a) conversión de accim (1,8 m²),
de pie; (b) la misma, sentado; (c) conversión del modelo de Pierce (1,8258 m²), de pie; (d) como (c), sin el término de
la actividad en el coeficiente convectivo del ambiente real de pythermalcomfort:

| Nivel de actividad | (a) | (b) | (c) | (d) |
|---|---|---|---|---|
| 110,7 W/persona | −0,045 K (0,20) | −0,116 K (0,34) | −0,058 K (0,14) | −0,058 K (0,14) |
| 115 W/persona | −0,325 K (0,60) | −0,398 K (0,75) | −0,331 K (0,53) | −0,056 K (0,14) |
| 126 W/persona | −0,943 K (1,44) | −1,021 K (1,58) | −0,966 K (1,41) | −0,051 K (0,13) |

Conclusiones (`notes/decisions.md`, «E-F1 measured again»): los dos SET coinciden (0,05–0,2 K) solo hasta unos
1,05 met; por encima, el de EnergyPlus es más alto (0,3 K a 1,1 met y 1 K a 1,2 met), y toda esa dependencia del nivel
de actividad es el término 5,66·(met − 0,85)^0,39 del coeficiente convectivo del ambiente real, que el código de
EnergyPlus solo tiene en el ambiente estándar; la superficie corporal de la conversión cambia el SET 0,01–0,02 K de
media.

**Pruebas.** `tests/core/test_pierce_set.py`, reescrito: el nivel de actividad es su parámetro (110,7, 115 y 126
W/persona; las tres simulaciones de un año corren a la vez, cada una en su carpeta), con las dos conversiones y las dos
posturas (24 casos medidos, dentro de 0,001 K); comprueba que la diferencia crece con el nivel de actividad, y que sin
el término de la actividad en el ambiente real de pythermalcomfort (una copia de su fuente 4.8.1 con esa condición
anulada; se omite con otra versión) queda en 0,05–0,06 K en los tres niveles. `_accis_model` ya no recibe
`monkeypatch` (lo usa una fixture de módulo), y `tests/core/test_indoor_adaptation.py`, que lo importa, lo llama así.

**Documentación.** Sección 4.9.2 (qué hace el código de EnergyPlus y qué dice su Engineering Reference, la tabla por
nivel de actividad, y corregida la frase que atribuía los 1,8 m² a EnergyPlus sin más), 4.9.3 y 4.7.6; `CHANGELOG.md`;
y `notes/BORRADOR_issue_EnergyPlus_SET_Pierce_2026-11-12.md`, el borrador del issue para el repositorio de EnergyPlus
sobre la diferencia entre su código y su Engineering Reference, que publica el autor si lo ve oportuno (el listado del
programa del SET de ASHRAE 55 que cita el código no está en la biblioteca: no comprobado).

## 48. Un modelo preparado para un gancho no se simula sin él en silencio (A4)

El hallazgo A4 de la autoauditoría del 11/11/2026: un modelo preparado por `apply_athb_setpoints`,
`apply_set_setpoints` o `apply_sun2026_setpoints` (con los programas `ApplyHookSetpoints_<zona>`) que se simulaba sin
el gancho —con el backend EMS de `run_ep`, su valor por defecto, o con el de la API sin pasárselo— corría con las
consignas del estándar de confort de sus zonas y las salidas del gancho a 0, sin error ni aviso. Decidido el
12/11/2026 (`notes/decisions.md`): opción (ii).

**Ahora.**

- `accim.sim.ems.hook_setpoints`: `hook_zones_of_file(path)` (las zonas con ese programa, leídas del texto del IDF,
  sin eppy, sea cual sea su versión de EnergyPlus), `missing_hook_message(models, backend)` y la clase
  `MissingHookWarning` (un `UserWarning`).
- `accim.run.run_ep`: con el backend EMS, un `ValueError` que nombra los modelos de la carpeta preparados para un
  gancho, antes de simular nada (`_check_setpoint_hooks`); dice con qué correrían y cómo simularlos
  (`run_ep(backend='api', hooks=[hook])`).
- `accim.sim.energyplus_api.runner`: `warn_without_setpoint_hook(idfs, before_programs)`; `run_simulation` avisa
  (`MissingHookWarning`) si el modelo está preparado para un gancho y no recibe ninguno en `before_programs`;
  `run_simulations` avisa una sola vez por todos sus modelos (cada simulación ya no repite el aviso), también a través
  de `run_ep(backend='api')` sin `hooks` con `runs_before_programs`.
- Los modelos simulados fuera de accim (EP-Launch, la línea de órdenes de EnergyPlus) siguen corriendo sin el gancho y
  sin aviso: queda documentado (secciones 4.9.1 y 4.9.3). La salida EMS opcional que proponía el hallazgo (los pasos
  ocupados sin consignas del gancho) no se añade.

**Pruebas.** `tests/core/test_missing_hook.py` (nuevo: el mensaje, las zonas de un fichero, el `ValueError` de `run_ep`
antes de simular nada, y el aviso de `run_simulation`, `run_simulations` y `run_ep(backend='api')`, uno solo por
llamada). En `tests/core/test_sun2026_set.py`, la prueba de los dos backends sin el gancho con el estándar 24
(`test_without_the_hook_both_backends_give_the_same_results_with_comfort_standard_24`) ahora comprueba con EnergyPlus
25.1 el error del backend EMS y el aviso del de la API, además de que sin el gancho los dos dan los mismos resultados.
`tests/core/test_table_optional_outputs.py` simulaba con el backend EMS un modelo con los objetos del ATHB (y
comprobaba que sus salidas eran 0): ahora lo simula con el backend de la API y el gancho, y comprueba el error del EMS.

## 49. `modify_accis` avisa cuando las zonas del estándar 23 pierden el inicio con el fichero climático (A25)

El hallazgo A25 de la autoauditoría del 11/11/2026: una llamada a `modify_accis` sin `epw` que reescribe los programas
de la métrica exterior (por ejemplo, la que solo cambia la métrica exterior del modelo personalizado de otra zona) los
deja empezando con PMOT, y las zonas de JPN Aqilah 2025 (23) pasan de la media móvil del fichero climático
(`Tout_metric`, `rmot_alpha`) al RMOT nativo de EnergyPlus, cuyo primer valor es un 21 % bajo (B4-1). Lo hacía sin el
aviso de RMOT (la llamada no da el estándar 23) y con un aviso que decía que su `rmot_alpha` empieza con PMOT, lo que
no es cierto para esas zonas (su código ya no lo lee). Decidido el 12/11/2026 (`notes/decisions.md`): opción (i).

**Ahora.**

- `accim.sim.accis.modify_accis`: guarda si los programas de la métrica exterior empezaban con los valores de un
  fichero climático antes de los cambios (`begins_with_weather_file`), y da el aviso de RMOT (`_warn_rmot_start`, con
  el texto `_RMOT_START_LOST`: «whose programs of the outdoor metric this call has written again without the weather
  file of the simulation») siempre que el modelo tiene zonas del 23 y deja de empezar con ellos en la llamada; si no
  empezaba con ellos, avisa como antes, solo cuando la llamada da el estándar 23.
- `accim.sim.ems.outdoor_metric.set_outdoor_metric_code`: el aviso de las métricas que empiezan con PMOT ya no
  incluye la de las zonas del 23 cuando los programas se escriben sin fichero climático (su código lee RMOT y su
  métrica no se usa); si ninguna otra métrica empieza con PMOT, no se da.
- La entrada `CustAST_metric = 2` de esas zonas se queda (sin usar), como antes, y vuelve a usarse si una llamada
  posterior da `epw`.

**Pruebas.** `tests/core/test_jpn_aqilah2025.py::test_modify_accis_warns_when_its_zones_lose_the_weather_file`: el caso
del hallazgo (un aviso de RMOT con el motivo, y el de PMOT solo con `rmot_7day`), una llamada que no toca la métrica
(conserva el inicio, sin avisos), otra posterior sin `epw` (no repite el aviso), la vuelta con `epw`, y un modelo con
todas las zonas del 23 (solo el aviso de RMOT). Documentación: la sección 4.2 (JPN Aqilah 2025) y la docstring de
`modify_accis`.

## 50. `drift_mode='window'` es un modo experimental, con un aviso; `'rate'` es el recomendado (A8)

El hallazgo A8 de la autoauditoría del 11/11/2026: con `drift_mode='window'` las dos consignas se recortan a
T_rm_in ± delta, y T_rm_in es la media móvil de la temperatura operativa de la propia zona, así que la consigna que el
estándar de confort deja lejos de la zona se va a su temperatura: la banda entre consignas queda en `delta_heat` +
`delta_cool` como mucho (2 K), y la calefacción o la refrigeración funcionan para mantener la zona a 1 K de su media
reciente. Es la decisión 6 del autor implementada tal cual, no un error. Decidido el 12/11/2026
(`notes/decisions.md`): opciones (i) y (iii); `'window'` no se redefine en la 1.2.0.

**Ahora.**

- `accim.sim.ems.drift_limiter.WINDOW_WARNING`: el texto del aviso (qué hace el modo, su banda, su coste y que `'rate'`
  es el modo recomendado); la docstring del módulo lo explica, con la medición de abril.
- `accim.sim.accis._warn_window_drift_mode`: `AddAccis` y `modify_accis` dan ese aviso (`UserWarning`) una vez por
  llamada cuando una zona recibe `drift_mode='window'` (en los argumentos o en `zone_arguments`), después de comprobar
  los argumentos; no cuando las zonas lo conservan en una llamada que no lo da, ni con `'rate'`.
- El módulo paramétrico (parámetro `drift_mode`, código 2) no avisa: daría un aviso por simulación; su documentación
  dice que es un modo experimental.

**La medición, repetida el 12/11/2026** (modelo de ejemplo, Sevilla, INT EN16798 categoría II, modo de confort 3,
`vrf_ac`, EnergyPlus 25.1; sin limitador → con `'window'` y sus valores por defecto en todas las zonas):

| Mes | Baterías de calefacción (kWh) | Baterías de refrigeración (kWh) | Electricidad del VRF (kWh) | Banda media (K) |
|---|---|---|---|---|
| Enero | 19,7 → 42 814 | 12 878 → 7552 | 9918 → 32 654 | 7,00 → 1,26 |
| Abril | 125,9 → 32 488 | 9520 → 4678 | 7817 → 21 715 | 7,00 → 1,97 |
| Julio | 10,4 → 4464 | 8209 → 9464 | 8249 → 11 709 | 7,00 → 2,22 |

(la banda media entre consignas en las horas ocupadas de Block1:Zone1, con el primer día ocupado, sin limitador).
Coincide con la del hallazgo salvo en `'rate'`: con 0,5 K/día ya no da exactamente lo mismo que no tener limitador,
como decía la autoauditoría, sino que limitó las consignas unos 0,2 K dos lunes de abril y uno de julio (12 h ocupadas
cada uno; ninguno de enero), con 27 kWh más en las baterías de calefacción de abril. La causa probable es la tarea S3,
posterior a la autoauditoría, que cambió el estado de la tasa a la media de las consignas aplicadas en las horas
ocupadas del último día ocupado (no se ha comprobado con el código anterior).

**Pruebas.** `tests/core/test_drift_limiter.py`: el aviso (una vez por llamada en `modify_accis` y en `AddAccis`,
también con `zone_arguments`; no con `'rate'`, ni cuando las zonas lo conservan, ni cuando los argumentos no son
válidos) y la medición de abril con EnergyPlus 25.1 (sin limitador, con `'window'` y con `'rate'`: energía de las
baterías, banda media, consigna media de calefacción y horas limitadas). Documentación: sección 4.2.7 del uso
detallado y la tabla de parámetros del módulo paramétrico.

## 51. El SET de referencia de la banda causal es el de pythermalcomfort: la documentación (decisión 9)

La documentación y las docstrings decían que los indicadores de la banda causal con el SET de pythermalcomfort eran
provisionales, hasta que los autores del modelo causal dijeran qué SET habían usado, y remitían a una pregunta de
`notes/questions.md` que ya está respondida. Decidido el 12/11/2026 (`notes/decisions.md`): el modelo de Sun, Brager y
Schiavon (2026) toma el SET de la ASHRAE Global Thermal Comfort Database II, versión 2.1, y el script que genera esa
versión de la base de datos lo calcula con `set_tmp` de pythermalcomfort (con sus valores por defecto: de pie); así que
ese es el SET de referencia, y el SET de Pierce de EnergyPlus queda como el indicador que cualquier modelo tiene sin
pythermalcomfort (lo aproxima solo hasta unos 1,05 met: sección 47).

**El código no cambia** (ninguna salida ni columna cambia de nombre; `Table(indoor_adaptation_indicators=True)` sigue
igual). Cambian los textos:

- Sección 4.7.6 del uso detallado: el párrafo «The indicators with the SET of pythermalcomfort (provisional)» pasa a
  ser «The reference SET of the causal band: that of pythermalcomfort», con el porqué, qué indicadores son los de
  referencia (las salidas del gancho del estándar 24 y los de `table_indicators(..., pythermalcomfort_set=...)`), qué
  queda con el SET de Pierce, y la nota de la postura: la base de datos calculó su SET de pie y los ganchos de accim
  sientan a los ocupantes con 1,2 met o menos (0,03–0,07 K menos); `'position': 'standing'` da el de la base de datos.
- Secciones 4.9.2 (la conclusión de E-F1) y 4.9.3 (un punto nuevo en las decisiones del estándar 24).
- Docstrings de `accim.data.postprocessing.indoor_adaptation` (el módulo, `PYTHERMALCOMFORT_SET_INDICATORS` y
  `table_indicators`) y de `accim.sim.comfort_hooks.apply_sun2026_setpoints` (`position`), y `CHANGELOG.md`.

Queda para el autor preguntar a Ruiji Sun si el SET del artículo es la columna `set` de la base de datos (inferido de
su script y del artículo anterior de los mismos autores); nada espera a esa respuesta.

## 52. `pythermalcomfort_set` con las entradas de los ocupantes de los objetos People (S4, opción (ii))

Decidido el 12/11/2026 (`notes/decisions.md`, decisión 9): los indicadores de la banda causal con el SET de
pythermalcomfort son los de referencia, así que deben poder tomar las entradas de los ocupantes que toma el gancho del
estándar 24 (las de los objetos People de cada zona en cada paso de tiempo), no solo valores constantes; lo necesitan
los casos (iii) y (iv) del estudio de validación (ropa por estación, modelo dinámico de ropa, velocidades del aire).

**Ahora.**

- `accim.sim.comfort_hooks.people_inputs(building, zones=None)`: los horarios de los objetos People de cada zona
  ocupada (actividad, ropa, método de cálculo de la ropa y velocidad del aire), la clave de sus salidas y la de las de
  sus ocupantes; `add_people_input_outputs(building, output_frequencies=None)`: pide las salidas con las que se calcula
  el SET después de la simulación (las condiciones de la zona, el *Schedule Value* de esos horarios y, con el modelo
  dinámico de ropa, *Zone Thermal Comfort Clothing Value*).
- `accim.sim.people.add_thermal_comfort_outputs(..., occupant_inputs=False)`: con `True`, las pide también (comprueba
  antes de cambiar nada que, con el modelo dinámico de ropa, haya un modelo Fanger o Pierce que la reporte).
- `set_of_results(results, hook, keys=None, frequency=None, people=None)`: con un gancho que lee entradas de los People
  (`met`, `clo` o `air_speed` None), las toma de esas salidas en cada fila (antes daba un `ValueError`), con la postura
  del metabolismo de cada fila; `people` son los horarios (`people_inputs`), o `hook.people`, que ahora ponen
  `apply_set_setpoints` y `apply_sun2026_setpoints`. Las filas en las que el gancho no calcularía el SET (actividad 0,
  ropa del modelo dinámico 0) son NaN. Si faltan las salidas: `MissingOccupantInputs` (un `ValueError`), que dice cómo
  pedirlas.
- `accim.data.postprocessing.indoor_adaptation.table_indicators(..., pythermalcomfort_set=...)`: además de números,
  `'people'` (para las tres entradas, o para cada una en el diccionario: `{'met': 'people', 'clo': 0.5, 'air_speed':
  'people'}`); los horarios se leen del modelo de cada simulación (el IDF de la carpeta actual cuyo nombre es el de su
  CSV hasta el fichero climático, o el de la clave `'idf'`), una vez por modelo; un gancho que lee entradas de los
  People da los de su modelo. Errores claros: falta el modelo, una zona de la tabla sin People, o faltan las salidas.

**Medición** (semana del 15 al 21 de julio del modelo de ejemplo con el estándar 24, Sevilla, EnergyPlus 25.1, 6 pasos
por hora): con los valores que leen los sensores del gancho, el SET de `set_of_results` es el del gancho (a 0,001 K);
con los de cada fila, difiere 0,012–0,013 K de media (0,14 K como máximo). Con filas de paso de tiempo, las horas dentro
de la banda causal con `'people'` son las mismas que las del gancho (27,8 y 34,3 de las 60 horas ocupadas de cada zona;
28 y 35 con filas horarias), frente a 24,7 y 31,2 con el SET de Pierce, 0,2 K más alto.

**De paso.** Esa medición mostró que el sensor de la temperatura radiante media de los ganchos (`SET_MRT_<zona>`) lee
la que EnergyPlus ha calculado para el propio paso de tiempo (igual a la salida de la misma fila), no la del paso
anterior, como decían la documentación y las docstrings; los de la temperatura del aire y la humedad sí leen las del
paso anterior. Corregido el texto (secciones 4.9.1 y 4.9.2, y las docstrings de `accim.sim.comfort_hooks`); el código
no cambia.

**Pruebas.** `tests/core/test_people_set_inputs.py` (nuevo): los horarios de un modelo, las salidas pedidas (también
con el modelo dinámico de ropa, y sin cambiar nada cuando falta un modelo que la reporte), `set_of_results` con cada
fuente de la ropa, la postura y entradas mezcladas, `table_indicators` con `'people'`, con la clave `'idf'` y con un
gancho, sus errores, y la simulación con EnergyPlus 25.1 contra las salidas del gancho del estándar 24.

## 53. El rango estacional de EN 16798-1 para la incomodidad a largo plazo, y la limitación del constante (A15)

El hallazgo A15 de la autoauditoría del 11/11/2026: `long_term_range=('en16798', categoría)` toma el mínimo de la
estación de calefacción (pensado para 1,0 clo) y el máximo de la de refrigeración (0,5 clo) de la tabla B.2 como un
rango constante de todos los pasos de tiempo, así que da por confortables las horas de verano demasiado frías y las de
invierno demasiado cálidas (21 °C en julio o 25,5 °C en enero, en una oficina de categoría II). Decidido el 12/11/2026
(`notes/decisions.md`): opciones (i), documentarlo, y (ii), un rango estacional con los límites de la propia norma.

**Ahora.**

- `accim.constants`: `EN16798_TABLE_B5` (los rangos de las estaciones de calefacción y de refrigeración de la tabla
  B.5 de EN 16798-1:2019, por tipo de edificio y categoría, leídos el 12/11/2026 en UNE-EN 16798-1:2020, p. 54) y
  `EN16798_SEASON_RUNNING_MEANS` (10 y 15 °C: los umbrales de θrm de la nota de la tabla).
- `accim.sim.ems.long_term_discomfort`: `LONG_TERM_RANGES` gana `'en16798_seasonal'`; `long_term_limits` devuelve
  para él un `SeasonalRange` (rangos de calefacción y refrigeración y sus umbrales; su método `limits(θrm)` da los
  límites); `seasonal_lines` escribe las líneas que fijan los límites del paso de tiempo en las variables locales
  `LongTermLower` y `LongTermUpper` del programa `CountLongTermDiscomfort_<zona>` a partir del sensor `RMOT`;
  `zone_lines` las pone delante y compara con ellas; `model_long_term_limits` las reconoce. El modelo declara y
  reporta lo mismo que con el rango constante. Hace falta el tipo de edificio en las categorías I a III.
- `accim.utils.verification` (comprobación 6): con el rango estacional, los límites de cada paso son los de la
  estación de la media móvil del paso anterior (la que lee el EMS), que necesita su salida.
- `accim.data.postprocessing.long_term_discomfort`: `range_limits(long_term_range, running_mean=None)` (los límites de
  un rango para `hours_outside_range` y `degree_hours`: dos números, o los de cada fila) y
  `table_indicators(df, zones, long_term_range=None, running_mean=None)` (los indicadores de una tabla con un rango de
  EN 16798-1, en lugar de las consignas de cada simulación; `Table(long_term_indicators=True)` no cambia).
- Docstrings de `AddAccis`, `add_accis_to_idf` y las clases del módulo paramétrico. La lista de la interfaz gráfica
  sigue teniendo solo los rangos de la tabla B.2.

Sin `long_term_range`, o con `'en16798'`, los IDF de salida no cambian (golden master idéntico).

**Medición** (modelo de ejemplo, Sevilla, INT EN16798 categoría II, modo de confort 3, EnergyPlus 25.1; rangos de las
oficinas de categoría II; dos semanas, 120 horas ocupadas por zona): del 15 al 28 de enero (θrm de 6,7 a 11,3 °C:
estación de calefacción diez de los días), 69,7 y 70,3 horas por encima del límite superior del rango estacional
(24 °C en la estación de calefacción), frente a 4,8 y 19,3 por encima de los 26 °C del constante; del 12 al 25 de marzo
(θrm de 11,0 a 18,3 °C), las mismas horas con ambos (58,2 y 55,7 por encima de 26 °C, ninguna por debajo).

**Pruebas.** `tests/core/test_long_term_discomfort_counters.py`: la tabla B.5 (los ocho rangos, tecleados de la norma)
y sus errores; el programa con el intérprete de Erl frente a las funciones de D1 con diez pares de media móvil y
temperatura; `range_limits` (las horas que el rango constante deja fuera, las filas sin media móvil y sus errores); el
modelo de `add_accis_to_idf`; y, con EnergyPlus 25.1 y los dos backends, las dos quincenas de la medición (resultados
idénticos, comprobación 6 sin discrepancias, y los totales iguales a los de las funciones de D1 con la media móvil del
paso anterior). `tests/core/test_long_term_discomfort.py`: `table_indicators` con los rangos constante y estacional.

## 54. El script del estudio de validación de F3 (`tools/indoor_adaptation_study.py`)

No es código del paquete: es una herramienta de desarrollo (`tools/`), como `compare_backends.py`. Con las elecciones
decididas el 12/11/2026 (`notes/decisions.md`, decisión 13), construye a partir de un modelo con el ACCIS los modelos
de los casos del estudio de validación del bloque F y los simula con el backend de la API de Python:

- `i_fixed`: consignas fijas de 20 y 26 °C (un estándar de confort definido por sus datos, en modo de confort 0);
- `ii_en16798` y `ii_ashrae55`: las consignas adaptativas de EN 16798-1 (categoría II) y ASHRAE 55 (80 %);
- `iii_seasonal` y `iii_dynamic`: el modelo causal del SET (estándar 24) con la ropa por estación (1,0 y 0,5 clo) y con
  el modelo dinámico de ropa de ASHRAE 55;
- `iv_v06`, `iv_v09` y `iv_v12`: el modelo causal con velocidades del aire de 0,6, 0,9 y 1,2 m/s en las horas de los
  ventiladores de la estación de refrigeración;
- `v_<caso>_r025`, `_r05` y `_r10`: los casos (ii) y (iv) (también `iii_dynamic`, que es el caso (iv) a 0,1 m/s) con
  el limitador de la deriva (`'rate'`) a 0,25, 0,5 y 1,0 K/día. En total, 26 casos.

Escribe `indicators.csv`, una fila por simulación: la energía de las baterías y la electricidad del VRF, la incomodidad
a largo plazo con el rango estacional de EN 16798-1 (sección 53), y los indicadores de la adaptación al clima interior,
los de la banda causal con el SET de referencia y las entradas de los People (`pythermalcomfort_set='people'`, sección
52) y con el SET de Pierce.

**Lo que no hace.** La referencia estática (a) del estudio, las consignas de PMV de `apply_pmv_setpoints`: sus modelos
no tienen las salidas del ACCIS que necesitan los indicadores de `Table`. Y las simulaciones del estudio en sí (un año
de cada caso en cada clima: un año de un caso del modelo causal tarda horas) no se han hecho: esperan al acuerdo del
autor con Ruiji Sun, al fichero climático del clima cálido y húmedo y, para 2050 y 2080, al jar del Future Weather
Generator. La entrada de `TODO.md` sigue abierta con lo que falta.

**Lo que han enseñado las pruebas** (una semana de enero y otra de julio del modelo de ejemplo en Sevilla, que es un
modelo de pruebas y no el del estudio). Dos cuestiones del diseño de los casos (iv) y (v) quedan abiertas en
`notes/questions.md` (12/11/2026), con sus números y sus opciones; el script mantiene los casos como se decidieron:

1. La velocidad del aire de los ventiladores está en las dos consignas. El hook del modelo causal convierte los dos
   límites de la banda del SET con la velocidad del aire del objeto People, así que los ventiladores suben también la
   consigna de calefacción (con 1,2 m/s, de unos 19 °C a 25–26,7 °C en sus horas) y las baterías de calefacción
   trabajan en julio en las primeras horas de los ventiladores (10,6 kWh en la semana con 1,2 m/s). La propuesta del
   bloque F tenía un `air_speed_cooling`, solo para la consigna de refrigeración.
2. El limitador (`'rate'`) limita todos los pasos de tiempo, también los no ocupados, a la media de las consignas de
   los pasos ocupados del día anterior ± la tasa. Con las consignas de un hook, que cambian dentro del día (y mucho
   más con los ventiladores), mantiene de noche las consignas de las horas ocupadas: con 1,2 m/s y 0,25 K/día, 344 kWh
   de calefacción en la semana de julio en vez de 10,6, y 1550 kWh de refrigeración en vez de 2044, la mayor parte de
   la diferencia en las horas no ocupadas. Así, el caso (v) del modelo causal mediría sobre todo eso, y no la deriva
   entre días. La sección 4.2.7 del uso detallado lo explica ahora.

## 55. Los dos backends con los modelos de `add_accis_to_idf`: el test de A24 y un hallazgo

Al repasar la definición de terminado de A24 (sección 46: ambos backends cuando cambia el código del EMS), su test con
EnergyPlus solo simulaba con el backend del EMS. Ahora simula también con el de la API de Python y compara.

**El hallazgo.** Con ese modelo los dos backends no dan ficheros idénticos: las salidas del EMS y las consignas de los
termostatos (los valores de sus schedules, que son lo único que accim le pasa a EnergyPlus) son idénticas en todos los
pasos de tiempo, pero el resto de las salidas difiere en las últimas cifras (hasta 5·10⁻¹⁰ K en las temperaturas de las
zonas y 5·10⁻³ J en las energías horarias, en dos días de julio del modelo de ejemplo). No lo causa A24 ni ninguna
tarea de esta sesión: ocurre igual, con los mismos números, con el código de `f3f9eb5`, y ocurre con cualquier modelo
de `add_accis_to_idf` (los que llevan el código de todos los estándares de confort), también sin editar. Con los IDF de
salida de `AddAccis`, que son los que comparan los tests de ambos backends, los ficheros son idénticos. La diferencia
nace antes del primer paso de tiempo que se reporta (ya está en el primer día de diseño), probablemente en las primeras
ejecuciones de los programas que EnergyPlus hace sin callbacks mientras dimensiona; la causa no está encontrada.

**Lo que cambia.** `tests/core/test_jpn_aqilah2025.py`: el test de la zona cambiada a mano compara de forma exacta las
salidas del EMS y los valores de los schedules, y el resto con una tolerancia relativa de 10⁻⁶. La sección 4.9 del uso
detallado lo dice, junto al caso ya conocido de los termostatos del PMV. `TODO.md` tiene una entrada P2 para encontrar
la causa. No cambia código del paquete.

## 56. Los checks 1 y 2 de `verify_accim_simulation` encuentran las zonas y las ventanas con «:» en el nombre

Era la única entrada P1 que quedaba en `TODO.md` (del 9/11/2026), hecha el 13/11/2026 a petición del autor.

**El fallo.** Los checks 1 y 2 partían el nombre de cada salida, `<clave>:<variable>`, por el primer «:». Con los
nombres de DesignBuilder (`Block1:Zone1`, como los del modelo de ejemplo) la clave quedaba en `BLOCK1` y no
encontraban ninguna salida: `verify_accim_simulation` se saltaba las zonas y las ventanas con un aviso, y
`AccimSimulationVerifier` lanzaba un `ValueError`. Es decir, con los modelos de la mayoría de los usuarios estos dos
checks no comprobaban nada.

**La corrección** (`accim/utils/verification.py`; la lógica de los checks no cambia):

- `_key_and_variable()`: la clave de una salida es el texto anterior a su último «:», como la lee
  `read_eso_using_readvarseso` (los nombres de las variables de EnergyPlus no llevan «:»). Sirve también para las
  columnas de los CSV, con sus unidades y su frecuencia.
- `_find_column()`: entre las columnas que contienen los dos fragmentos, se queda con la de clave más cercana (la
  clave exacta; luego la que contiene el fragmento como palabras completas; luego dentro de un nombre más largo), y lo
  mismo con la variable. Así las salidas de `Block1:Zone1` no se toman de `Block1:Zone10`.
- Cada ventana se comprueba con el factor de apertura de su propia superficie (la que mueve su actuador
  `<ventana>_VentOpenFact`) y con la consigna de refrigeración y la ocupación de su propia zona; antes, con los de la
  primera ventana de la zona y los de la primera zona.

**Lo que informan ahora** (antes se lo saltaban), medido con el modelo de ejemplo en Sevilla:

- *Check 1*: los pasos de tiempo en que el sistema de una zona está encendido y la zona, fuera de su consigna. En la
  semana de julio de las pruebas de F3, 77 y 71 horas (de las 168 de cada zona) con las consignas fijas de 20 y 26 °C,
  6 y 17 con EN 16798-1 y 15 y 26 con ASHRAE 55; en la de enero, 18 y 21, 43 y 43, y 55 y 50. En esas horas las
  baterías dan del 86 al 99 % de su máximo de la semana: el sistema está al límite. No es un error del EMS, sino del
  sistema del modelo de ejemplo, que no mantiene la consigna.
- *Check 2 de la función*: en una semana de abril en modo mixto, 213 desajustes que no son errores del EMS. Compara las
  condiciones con las salidas del mismo paso de tiempo (el EMS abre y cierra con la temperatura operativa del paso
  anterior) y con constantes de 20 y 6 °C para la consigna de ventilación y la temperatura exterior mínima, que en los
  modelos de accim se calculan en cada paso. La clase `AccimSimulationVerifier`, que las lee de las salidas del EMS y
  descarta los pasos del retardo, no da ninguno en la misma simulación.

**Los tests.** Seis tests nuevos en `tests/core/test_verification.py`: la clave y la variable de una columna; la
columna más cercana; el check 1 y el check 2 con salidas inventadas del modelo de ejemplo (con el código anterior se
saltaban las 2 zonas y las 6 ventanas); y dos con EnergyPlus (el check 1 de dos días de julio, igual que el cálculo
directo con el CSV, y los dos checks y la clase con tres días en modo mixto). Cuatro tests antiguos (seis casos: el del
limitador de la deriva y los de la incomodidad a largo plazo) exigían que `verify_accim_simulation` no diera ningún
desajuste en simulaciones del modelo de ejemplo, cuando el check 1 se saltaba sus zonas; ahora exigen que no lo dé
ningún otro check. No son más laxos en lo que comprobaban: los checks 3 a 6.

**Lo que queda por decidir** (`notes/questions.md`, 13/11/2026): qué deben informar los checks 1 y 2. Para el check 1:
dejarlo así, informarlo aparte de los desajustes (para que un resultado vacío signifique que el EMS funciona) o poder
saltárselo. Para el check 2: dejarlo así, darle a la función el de la clase, o escribirlo como los checks 3 a 6 (la
apertura de cada ventana contra las condiciones de su programa con los valores que lee el EMS, exacto). Mientras
tanto queda como estaba, con la documentación (sección 4.6.1) diciendo qué informa cada uno.

## 57. Los checks 1 y 2 de la verificación: el check 1 aparte, un check 2 exacto y una sola implementación

Decidido por el autor el 13/11/2026 («Haz los checks 1 y 2») sobre la pregunta que dejó abierta la sección 56: la
recomendación de Claude Code, es decir, informar el check 1 aparte de los desajustes, escribir el check 2 como los
checks 3 a 6 y tener una sola implementación para la función y la clase.

**Check 1: aparte de los desajustes.** Sus filas (`Check1_Cooling` y `Check1_Heating`: el sistema de una zona
encendido y la zona fuera de su consigna en más de `tolerance`) hablan del sistema de climatización, no del EMS. Ya no
están en la tabla que devuelve `verify_accim_simulation`, de modo que un resultado vacío significa que el EMS hace lo
que dicen sus programas. Se cuentan en el resumen, están en `resultado.attrs['setpoints_not_met']` (una tabla con las
mismas columnas) y el argumento nuevo `setpoints_not_met=True` las añade al resultado, como antes.

**Check 2: exacto.** Compara el factor de apertura de cada ventana con el de sus programas del EMS
(`SetMyVOF_<ventana>` y `SetWindowOperation_<ventana>`), con los valores que estos leen al principio de cada paso de
tiempo. Qué leen se midió con EnergyPlus 25.1, no se supuso:

- del paso anterior: la temperatura operativa de la zona y si el sistema enfrió o calentó (con los sistemas
  existentes, la carga hasta las consignas del termostato);
- del propio paso: la temperatura exterior y la velocidad del viento de la zona, los ocupantes, y la consigna de
  refrigeración, la consigna de ventilación y la temperatura exterior mínima que calcula el EMS.

Con esos valores la réplica es exacta (diferencia máxima del orden de 1e-15) en siete simulaciones: modo 2 con control
de ventilación 0 y 2, modo 1 con 0 y 1, dos de ellas también con una velocidad máxima del viento que se alcanza, y un
modelo con radiadores (`ex_mm`). Además coincide con los propios programas, ejecutados con el intérprete de Erl, en 14
combinaciones. Es un solo identificador, `Check2_OpeningFactor`, con `calculation_tolerance`, para los tres modos; la
descripción de cada desajuste lleva los valores leídos. En la semana de abril en modo mixto en la que el check
anterior daba 213 desajustes falsos, ahora no da ninguno.

Dos condiciones:

- Necesita las salidas con frecuencia de paso de tiempo. Con las horarias no se hace, y el resumen lo dice.
- Los programas leen la temperatura exterior y el viento *de la zona* (a la altura de su centroide), que las salidas
  estándar no tienen. `output_type='detailed'` las añade ahora en modo mixto (y, con `ex_mm`, la carga hasta las
  consignas). Sin ellas se usan las del sitio y el resumen lo avisa: en el modelo de ejemplo el viento de las zonas es
  el 49 % del del sitio, lo que no da ningún desajuste falso con la velocidad máxima por defecto (50 m/s) y da 75 y 480
  (de 6042 valores) con 1 m/s. Las salidas estándar no cambian; si deben llevarlas queda como entrada nueva de
  `TODO.md`. Las salidas detalladas en modo mixto sí cambian, a propósito: las tres configuraciones del golden master
  que las usan (`b02_vrf_mm_grid`, `b13_vrf_mm_scheduled_vent` y `s02_add_modify`) se han vuelto a escribir, y solo
  difieren de las anteriores en esos objetos `Output:Variable` (comprobado: sin ellos, el texto es idéntico).

**Una sola implementación.** `AccimSimulationVerifier` ejecuta el mismo código (`_setpoints_not_met()` y
`_window_mismatches()`): `violations['setpoint']` son las filas del check 1 y `violations['window']`, los desajustes
del check 2. Tiene los argumentos nuevos `tolerance` y `calculation_tolerance`, sigue leyendo el CSV que haya junto al
ESO y ya no lanza `ValueError` si falta una salida: el resumen dice qué no se comprueba y por qué. Desaparecen sus
identificadores (`Check1_TooHot`, `Check1_TooCold`, `Check2_Cond…`) y los de la función (`Check2_HVACmode…`). El
módulo pasa de 1990 a 1397 líneas.

**Otros cambios.** `accim.utils.read_csv_outputs()` (nueva, pública) lee el CSV de `ReadVarsESO` igual que
`read_eso_using_readvarseso()` devuelve las salidas; es la parte de esta que leía el CSV. Los dos archivos de tests que
esa mañana pasaron a exigir «ningún desajuste salvo los del check 1» vuelven a exigir un resultado vacío.

**Los tests** (`tests/core/test_verification.py`, 38): el check 1 con salidas inventadas (las filas aparte, con
`setpoints_not_met=True`, con otra tolerancia, y las baterías encontradas por los sensores del EMS o por su nombre);
el factor de apertura que espera el check 2 contra los programas ejecutados con el intérprete de Erl (`vrf_mm` y
`ex_mm`, siete casos de modo y control de ventilación, 1500 pasos aleatorios cada uno); el check 2 con salidas
inventadas (cada condición que cierra la ventana, una ventana mal abierta y otra mal cerrada, las salidas del sitio con
su aviso, las horarias sin comprobar); las salidas detalladas de modo mixto; y, con EnergyPlus 25.1, el check 1 de dos
días de julio, el check 2 de tres días de abril y mayo en cuatro configuraciones (salidas detalladas y estándar, modos
2 y 1, control 0 y 2), con la clase y con una ventana abierta a propósito, y el check 2 de una semana del modelo con
radiadores.

## 58. El estudio de validación de F3: ventiladores que controlan los ocupantes (`air_speed_heating`)

Resuelve la pregunta que quedó abierta el 12/11/2026 (sección 54), a petición del autor el 13/11/2026. Las decisiones
las tomó Claude Code por delegación y son **provisionales**: son elecciones del diseño del estudio, para acordar con
los autores de los modelos (entrada del mensaje a Ruiji Sun en `TODO.md`). Los valores por defecto de accim no cambian.

**El problema 1: los ventiladores subían también la consigna de calefacción.** El gancho del estándar 24 convierte los
dos límites de la banda causal del SET con una sola velocidad del aire, la del objeto People (decisión 5 del autor del
10/11). Con 1,1 met, 0,5 clo y 50 % de humedad, las consignas de 19,09 y 28,18 °C de SET son 20,1 y 28,9 °C a 0,1 m/s,
y 23,9 y 32,5 °C a 1,2 m/s: los ventiladores subían casi 4 K la consigna de calefacción, y las baterías de calor
funcionaban en sus horas. Además, el SET de una zona a 22 °C con 1,2 m/s es 16,7 °C (por debajo de la banda), cuando
sus ocupantes tendrían el ventilador apagado (21,1 °C).

**La solución: `air_speed_heating`.** Argumento nuevo de `SetSetpointHook`, `Sun2026SetpointHook`,
`apply_set_setpoints()` y `apply_sun2026_setpoints()` (`None` por defecto: sin él no cambia nada). Con él, la velocidad
del aire del gancho (o del objeto People) es la de unos ventiladores que controlan los ocupantes, que solo los usan
cuando los necesitan:

- la consigna de refrigeración se invierte con la velocidad de los ventiladores, y la de calefacción con
  `air_speed_heating` (0,1 m/s, aire en calma);
- el SET de cada zona (salidas `SET_<zona>`, `TSV_causal_<zona>` y `HoursInCausalBand_<zona>`, y `set_of_results()`)
  es el de aire en calma mientras no supere la consigna de refrigeración del SET, y el de los ventiladores cuando la
  supera;
- `table_indicators(pythermalcomfort_set={..., 'air_speed_heating': 0.1})` aplica la misma regla al SET de referencia
  de los indicadores, con el límite superior de la banda causal como umbral.

Es una corrección del lado cálido, como la de EN 16798-1 para los ventiladores (B.2.3 y tabla B.4: solo en verano, por
encima de 25 °C y con control personal; comprobado en la norma). El SET del modelo Pierce de EnergyPlus no puede seguir
esta regla (usa la velocidad del schedule en todas las horas); el SET de referencia es el de pythermalcomfort.

**El problema 2: el limitador de la deriva con consignas que cambian dentro del día.** `drift_mode='rate'` limita cada
paso de tiempo, también los no ocupados, a ± la tasa alrededor de la media de las consignas aplicadas en las horas
ocupadas del día anterior. Con ventiladores solo en las horas ocupadas, mantenía todo el día las consignas de esas
horas: con 1,2 m/s y 0,25 K/día, 343,6 kWh de calefacción en vez de 10,6 y 1549,6 kWh de refrigeración en vez de
2043,7 en la semana de julio. Eso no es una deriva entre días.

**Lo decidido para el problema 2.** El limitador se queda como está (cambiarlo es rediseñar F2, y la alternativa
correcta necesita memoria de las consignas de cada hora del día anterior). Se quita la causa en el estudio: la velocidad
de los ventiladores es la de todas las horas de la temporada de refrigeración (antes, la de las horas ocupadas). El
schedule dice la velocidad que los ocupantes *pueden* tener; las consignas de las horas no ocupadas son las que el
sistema mantendría para ellos, como en los demás casos, que tampoco tienen consigna reducida.

**El script** (`tools/indoor_adaptation_study.py`): los casos con ventiladores usan `air_speed_heating=0.1`
(`--air-speed-heating`; −1 para el comportamiento anterior) y el schedule de todas las horas (`--fan-hours 7 19` para
las horas ocupadas, como antes).

**Medido con los dos cambios** (semana del 15 al 21 de julio, modelo de ejemplo, Sevilla; entre paréntesis, antes):

| | 0,6 m/s | 0,9 m/s | 1,2 m/s |
| :--- | :--- | :--- | :--- |
| Baterías de calor, sin limitador (kWh) | 0 (0) | 0 (1,4) | 0 (10,6) |
| Baterías de calor, con limitador a 0,25 K/día (kWh) | 0 (27,8) | 0 (193,3) | 0 (343,6) |
| Baterías de frío, sin limitador (kWh) | 1546 (2082) | 1414 (2059) | 1341 (2044) |
| Limitador a 0,25 / 0,5 / 1,0 K/día: frío | +2,4 / +0,2 / −1,1 % | +5,1 / +1,9 / −0,8 % | +6,7 / +3,1 / −0,5 % |

Antes, el limitador cambiaba el frío de 1,2 m/s un −24 %. Los casos sin ventiladores y la semana de enero dan lo mismo
que el 12/11.

**Lo que queda, sin decidir.** El limitador sigue actuando sobre todo *dentro* del día con las consignas del gancho,
que siguen la temperatura radiante, la humedad y la ropa. En esa semana, la consigna de refrigeración cambia de 0,2 a
0,9 K dentro de las horas ocupadas de cada día sin ventiladores y de 2,0 a 3,5 K con 1,2 m/s, mientras que su media
diaria cambia de 0,16 a 0,25 K y de 0,02 a 1,35 K entre días; el limitador toca alguna consigna en 81, 70 y 25 de las
120 horas ocupadas sin ventiladores, y en 86, 75 y 56 con ellos. Por eso la sensibilidad del ahorro a la tasa de deriva
es limpia en las consignas adaptativas del caso (ii), constantes dentro del día, y la del modelo SET causal mezcla la
deriva entre días con el perfil de cada día. `TODO.md` tiene una entrada nueva con la alternativa (limitar la consigna
de cada hora respecto a la de la misma hora del último día ocupado), para que el autor decida con los autores de los
modelos si los casos del SET causal siguen en el caso (v).

**Los tests** (cinco nuevos, en `tests/core/test_sun2026_set.py` y `tests/core/test_people_set_inputs.py`): las
consignas con `air_speed_heating` son exactamente la de calefacción del aire en calma y la de refrigeración de los
ventiladores (bisección, con las dos temperaturas radiantes, y tabla); el SET de la regla; el gancho del estándar 24
con un controlador simulado; `set_of_results()` y `table_indicators()` con las entradas de los objetos People; y, con
EnergyPlus, tres días de julio del modelo de ejemplo con ventiladores de 1,2 m/s (consignas, SET de cada paso y
baterías de calor apagadas).

## 59. Los archivos climáticos futuros con el jar del Future Weather Generator (E4)

Las dos entradas de E4 de `TODO.md` esperaban el jar de la herramienta. El autor descargó FWG CMIP6 Global 5.3.0 y lo
dijo el 17/11/2026, junto con una actualización reciente de pyfwg (0.4.0, la instalada y la última de PyPI).

**Lo que se encontró con el jar.**

- La versión 5.3.0 usa el *FWG Engine* (la herramienta global desde su versión 5), con otra línea de órdenes:
  `java -jar <jar> -g -epw=... -models=... -ensemble=...`. Rechaza los 8 argumentos posicionales que `morph_epws`
  le daba con su motor por defecto (`engine='java'`): «Unknown or malformed option... Baseline EPW is required». Es
  decir, `morph_epws` no podía transformar ningún EPW con la herramienta actual. Con `engine='pyfwg'` sí funcionaba
  (8 EPW futuros de Sevilla en 5,8 min con los 20 modelos).
- Sus clases son de Java 17 (versión de archivo de clase 61). El Java del PATH del servidor es el 1.8.0_481, con el
  que la herramienta se para con un `UnsupportedClassVersionError`. En el servidor hay un Java 17 y un Java 25 de
  otros programas (ANSYS y PyCharm), que se pusieron delante en el PATH del proceso para las pruebas; no se instaló
  nada.
- Escribe los EPW futuros en la carpeta `weather` de su carpeta de salida, con el nombre de la localidad del EPW
  (`ESP_-_SEVILLA_Ensemble_ssp585_2080.epw`), y deja además una línea base del EPW con la radiación solar revisada
  (cambia la radiación extraterrestre, las iluminancias, la luminancia cenital y la visibilidad; no las temperaturas,
  la humedad ni las irradiancias).
- Tiene 23 modelos climáticos; `DEFAULT_GCMS` de accim tiene 20 (faltan `CNRM_CM6_1`, `EC_Earth3_Veg_LR` y
  `GFDL_ESM4`).

**Los cambios** (`accim/data/morphing.py`):

- `fwg_jar_info(fwg_path)` lee del jar, sin ejecutarlo, la versión de la herramienta, la de su motor (del manifiesto)
  y el Java que necesitan sus clases: `{'version': '5.3.0', 'engine': '1.2.0', 'java': 17}`.
- `morph_epws` comprueba el Java del PATH contra el jar antes de mover ningún archivo, con los dos motores, y da un
  `RuntimeError` que dice qué Java hace falta y cuál hay.
- Con `engine='java'` y un jar del FWG Engine, ejecuta su línea de órdenes, la misma que construye pyfwg 0.4.0 con
  las mismas opciones (la referencia, por la decisión del autor del 10/11/2026), y recoge los EPW de la carpeta
  `weather`. Con los dos motores salen los mismos archivos, byte a byte (también con Java 25). Los demás jars siguen
  con los 8 argumentos de antes; las versiones 3 y 4 de la herramienta tienen otras líneas de órdenes (en pyfwg),
  que no se han podido comprobar sin sus jars: el error de `morph_epws` y la documentación dicen que se use
  `engine='pyfwg'` para ellas, y `TODO.md` tiene una entrada nueva.
- `fwg_options_interpolation_method_id` admite, con el FWG Engine, los identificadores de pyfwg (0, la ponderación
  por distancia inversa, la de la herramienta por defecto; 1, la bilineal...) o sus nombres
  (`ENGINE_INTERPOLATION_METHODS`). La documentación decía que 0 era la bilineal, lo que solo vale para las
  versiones antiguas.

**El notebook How-to** `using_morph_epws` (`jupyter_notebooks/future_weather_files`, con el modelo de ejemplo y el EPW
de Sevilla): lee el jar, transforma el EPW con el motor y los modelos por defecto, compara las temperaturas de los
nueve archivos, simula un modelo en ventilación natural con el ACCIS (EN 16798-1, categoría II) y compara su
incomodidad a largo plazo con `Table(long_term_indicators=True)`. Ejecutado con `docs/prepare_howto_notebooks.py`
(9 min, sin problemas) y exportado. La temperatura media anual de Sevilla pasa de 18,4 °C a entre 20,0 y 22,9 °C, y
las horas ocupadas por encima del límite superior, del 25,4 % al 30,4–40,6 % (12 266 Kh con SSP5-8.5 en 2080, frente
a 5314 Kh hoy).

**Los tests** (`tests/core/test_morphing.py`): la información de un jar (del FWG Engine, de una versión anterior, no
jar), la versión de Java, la línea de órdenes y los archivos del FWG Engine con sus opciones, un fallo de la
herramienta con cada tipo de jar y la comprobación del Java con los dos motores; y tres con la herramienta real, que
se saltan sin el jar (`ACCIM_FWG_JAR`) o sin el Java que necesita: los dos motores dan los mismos EPW, y la línea de
órdenes de `engine='java'` es la de pyfwg.

**Queda** comprobar las versiones 3 y 4 con sus jars, e instalar un Java 17 o posterior en el PATH del servidor (cosa
del autor) para no tener que ajustar el PATH en cada sesión.

## 60. `read_eso_using_readvarseso` conserva todo el periodo de simulación

Era una entrada P2 de `TODO.md` del 9/11/2026 (encontrada con B1). Con `only_run_period=True` (el valor por defecto,
el que usan `verify_accim_simulation`, `AccimSimulationVerifier` y el módulo paramétrico), el lector separaba los
periodos de dimensionado del periodo de simulación por un salto atrás del mes en las fechas, y recortaba a sus últimas
8760 filas los archivos sin ese salto y con más de 8800 filas.

**Los dos fallos**, medidos con EnergyPlus 25.1 y el modelo de ejemplo:

- Una simulación de 74 días con salidas cada paso de tiempo y sin periodos de dimensionado (10 656 filas) quedaba en
  8760 filas, empezando el 14 de enero a las 04:10.
- Con los periodos de dimensionado del modelo en las salidas (15 de julio, agosto y septiembre, y 15 de enero, en ese
  orden) y la simulación desde el 1 de enero, el único salto atrás era el de septiembre a enero: el día de diseño de
  invierno se tomaba como primer día del periodo de simulación.

**La corrección** (`accim/utils/outputs.py`): los entornos se separan por la continuidad de las fechas y horas de las
filas. Dentro de un entorno, cada fila es una hora posterior del mismo día o, tras las 24:00, la primera del día
siguiente (con o sin 29 de febrero, y del 31 de diciembre al 1 de enero). ReadVarsESO escribe las salidas diarias,
mensuales y del periodo en la fila del último paso de tiempo, así que todas las filas tienen fecha y hora. Además,
`read_eso_using_readvarseso` lee en el archivo ESO la fecha y hora del primer registro del último entorno, lo que
distingue también un periodo de dimensionado que acaba el día antes de que empiece la simulación (las fechas solas no
pueden). `read_csv_outputs` tiene el argumento nuevo `run_period_start`, que dan `read_eso_using_readvarseso` y
`AccimSimulationVerifier` (con el CSV junto al ESO).

**Los tests** (`tests/core/test_utils_outputs.py`, nuevo): los entornos de filas inventadas (con los casos del año
bisiesto, el fin de año, un día que falta...), los dos fallos con CSV inventados (el código anterior da 8760 filas
desde el 14 de enero y el día de diseño de invierno), la fecha del ESO, y una simulación con EnergyPlus de los días
de diseño y del 16 de enero al 31 de marzo, con las salidas en todas las frecuencias.

## 61. Los tests que necesitan los modelos de pythermalcomfort se saltan si numba no carga

Era una entrada P2 de `TODO.md` de la sesión del 12/11/2026. En el servidor, Smart App Control de Windows bloqueó las
DLL de numba (11 y 12 de noviembre), así que `import pythermalcomfort.models` daba un `ImportError`. Los tests
comprobaban `pytest.importorskip('pythermalcomfort')`, que importa sin numba, y luego fallaban al usar los modelos,
cuando la regla 1 de las instrucciones pide saltar, no fallar, si falta una dependencia. `pytest.importorskip` de los
modelos tampoco basta: salta ese `ImportError` con un aviso hasta pytest 9.0 y ya no desde la 9.1, y su
`exc_type=ImportError` necesita pytest 8.2 (el repositorio admite la 8.0).

**El cambio** (solo en los tests): `tests/core/_optional.py` tiene `pythermalcomfort_models()`, que importa
`pythermalcomfort.models` o salta el test diciendo por qué. Lo usan los 25 guardas de seis archivos de tests. Tres
tests creaban un gancho del SET por tabla (que calcula sus consignas al crearse) para comprobar otras cosas: ahora lo
crean por bisección, que no calcula nada entonces, y así no necesitan pythermalcomfort.

**Comprobado** con un plugin (en la carpeta de trabajo, no en el repositorio) que hace fallar `import numba` como lo
hacía Smart App Control, en todos los procesos: antes fallaban 21 tests; ahora ninguno, y los que necesitan los
modelos se saltan con el motivo.

## 62. Los ganchos del SET informan de las horas con consignas en los límites de su rango (A6)

Era una entrada P2 de `TODO.md` (hallazgo A4-1 de v04): las consignas del SET fuera del rango de la bisección
(`temperature_range`, de 10 a 40 °C por defecto) se quedaban en sus límites sin ningún aviso. El gancho del ATHB ya lo
decía desde la tarea H4; ahora los del SET hacen lo mismo.

**El cambio** (`accim/sim/comfort_hooks.py`): con cualquiera de los dos métodos, `SetSetpointHook` y
`Sun2026SetpointHook` dicen en cada paso de tiempo si una consigna de la zona está en un límite (la salida sumada
`SETsaturated_<zona>`, en horas, que añaden `apply_set_setpoints()` y `apply_sun2026_setpoints()`; con
`tr_mode='zone'`, la temperatura de aire encontrada en el límite), acumulan las horas de los periodos de simulación
fuera de los días de calentamiento en `saturated_hours` y avisan al final de la simulación (`finish()`). Por ejemplo,
con 1,0 clo, 1,1 met y 0,1 m/s, la consigna de calefacción de 19 °C de SET es 15,8 °C (40 % de humedad), así que con
un rango desde 16 °C queda en 16 °C.

**El nombre** no lleva «_» tras SET: `Table` promedia las columnas cuyo nombre contiene `EMS:SET_` (la del SET de la
zona), y con `SET_saturated` habría promediado también estas horas en vez de sumarlas. `Table` la llama
`<zona>_SETsaturated (h)`.

**Los tests**: el gancho con un controlador simulado (tabla, bisección con las dos temperaturas radiantes, días de
calentamiento, pasos sin valores de los sensores, el aviso y su ausencia dentro del rango), los objetos que añaden las
dos funciones, los nombres y la agregación en `Table`, y una simulación con EnergyPlus de dos días de enero con el
rango desde 18 °C, en la que la salida coincide en cada paso con la bisección de los valores que leen los sensores.

**Lo que se vio con el estándar 24** (una pregunta abierta de `notes/questions.md`, 2026-11-17): con `tr_mode='zone'`
(el valor por defecto del estándar 24), el rango es el de la temperatura del aire que busca la bisección, no el de la
consigna que recibe el termostato, que es la media de esa temperatura y la radiante media de la zona. En las dos semanas
de los tests con EnergyPlus del modelo de ejemplo en Sevilla (8–14 de enero y 15–21 de julio), la temperatura del aire
cuyo SET es la consigna de calefacción del SET (19,09 °C) quedó por debajo de 10 °C en todos los pasos de enero y en el
62–64 % de los de julio, porque la temperatura radiante media de las zonas era alta (25 y 29 °C de media). La consigna
de calefacción fue entonces (10 + TRM)/2: de media, 2,4 K más alta en enero (3,5 K en las horas ocupadas) y 1,0 K en
julio que con un rango de −20 a 40 °C, con el que ninguna consigna llega a un límite. El test del estándar 24 con
EnergyPlus comprueba ahora la salida en esas dos semanas. No he cambiado el rango por defecto, que decidió el autor
con F1; la pregunta recomienda aplicar `temperature_range` a la consigna del termostato (la temperatura operativa) en
vez de a la temperatura del aire, de modo que el rango signifique lo mismo con los dos valores de `tr_mode`. El autor
lo decidió así el 2026-11-18 (§65).

## 63. Los tests de `tests/core` se saltan sin besos, en vez de fallar

Era una entrada P2 de `TODO.md`: la tarea G5 dio `pytest.importorskip('besos')` a los cuatro tests del hallazgo de
v04 §3.4, pero otros tests de `tests/core` también necesitaban besos y fallaban sin él, cuando la regla 1 de las
instrucciones pide saltarlos: `test_modifyaccis_setast.py` importaba el módulo paramétrico al nivel del módulo (un
error al recoger los tests), doce ficheros y el golden master leían los modelos con `besos.eppy_funcs.get_building`, y
otros importaban el módulo paramétrico en algunos tests.

**El cambio**: los tests leen los modelos con `read_model()` de `tests/core/_optional.py`, que usa
`accim.sim.accis.load_idf` (eppy) si eppy aún no tiene un IDD en la sesión y, si ya lo tiene, lee el modelo con ese
IDD, como hacía besos: los tests leen modelos de EnergyPlus 25.1 y 25.2 en una misma sesión, y `load_idf` lanza un
`ValueError` con un modelo de otra versión que la del IDD de la sesión. Los scripts que `test_energyplus_versions.py`
ejecuta en procesos nuevos (solo con EnergyPlus 26.2) usan `load_idf`. Los tests del módulo paramétrico llaman antes a
`pytest.importorskip('besos')`, y el runner del golden master lee los modelos con `load_idf` (con besos solo en el modo
`--legacy`, el de accim 0.x).

**El golden master**: `get_building` de besos devuelve un IDF de geomeppy, que escribe los números del modelo de
entrada tal cual, mientras que eppy escribe algunos de otra forma (`2.0` como `2`, `0.00000001` como `1e-08`), como
ya pasó con `AddAccis` en 1.1.0. Los ficheros dorados de las nueve configuraciones de las funciones en memoria (`s01` a
`s09`) se escribieron de nuevo tras comprobar, línea a línea, que solo cambiaban esos números (de 7 a 18 líneas en cada
una, con los mismos valores); el README del golden master lo cuenta.

**La comprobación**: con un plugin que impide importar besos en todos los procesos (también en los que lanzan los
tests), en HEAD la recogida de `test_modifyaccis_setast.py` fallaba, lo que detiene `py -m pytest tests/core` antes de
ejecutar ningún test, y once ficheros daban 6 fallos y 20 errores. Tras el cambio, `tests/core` sin besos: 1649 pasan
y 19 se saltan (15 por besos y 4 por EnergyPlus 26.1 o el jar del Future Weather Generator); con besos: 1664 pasan
y se saltan los mismos 4.

## 64. La media de ASHRAE 55 con un fichero `.stat` junto al EPW (E1)

Era la primera mitad de una entrada P2 de `TODO.md`: con un fichero `.stat` junto al fichero climático (`Seville.stat`
para `Seville.epw`, como vienen los ficheros climáticos de EnergyPlus y como los escribe el Future Weather Generator de
`morph_epws`), EnergyPlus no calcula la media de ASHRAE 55 (PMOT) con los 30 días anteriores, sino que toma la media
del mes de cada día del `.stat`, y `compute_setpoints`, `energyplus_running_means` y el check 4 de
`verify_accim_simulation` no lo reproducían (estaba documentado). Con un EPW futuro de Sevilla de FWG (ssp585, 2080) y
su `.stat`, PMOT cambia 1,88 K de media (7,71 K como máximo, en los cambios de mes) y la temperatura de confort de INT
ASHRAE 55, 0,58 K (2,39 K).

**El cambio** (`accim/sim/preview.py`): `read_stat_monthly_means()` lee las medias como `ThermalComfort.cc` de
EnergyPlus 25.1 (la octava línea tras «Monthly Statistics for Dry Bulb temperatures», que es la de «Daily Avg»,
separada por tabuladores, columnas 3 a 14), y `stat_file_of()` da el `.stat` de un EPW. `energyplus_running_means()` y
`compute_setpoints()` tienen el argumento `stat_file`: `'auto'` (por defecto) lee el `.stat` que haya junto al EPW,
como EnergyPlus; `None` lo ignora; o la ruta de otro. Un `.stat` sin esas medias da un `ValueError` (EnergyPlus tomaría
0 °C sin avisar). El check 4 lo usa, y su resumen lo dice.

**Lo que queda**: los EPW de 366 días (años bisiestos). Según el código de EnergyPlus, lee los 30 días anteriores del
EPW por líneas desde el 1 de enero, y solo cuenta 366 días si el periodo de simulación es de un año bisiesto; hay que
medirlo con EnergyPlus antes de reproducirlo, así que la entrada de `TODO.md` queda solo con eso.

**Los tests**: la lectura de un `.stat` sintético y de uno real de EnergyPlus (Golden, Colorado), los errores, las
medias y los setpoints con y sin `.stat`, el check 4, y una simulación con EnergyPlus 25.1 del 20 de enero al 10 de
febrero con un `.stat` junto al EPW: PMOT es la media de enero y luego la de febrero del `.stat`, y los setpoints de
INT ASHRAE 55 son los de `compute_setpoints` (sin el `.stat`, no lo son).

## 65. El rango de las consignas del estándar 24 con la temperatura radiante media de las zonas

Era la pregunta abierta del 2026-11-17 (§62): con `tr_mode='zone'`, el valor por defecto del estándar 24,
`temperature_range` (de 10 a 40 °C) era el rango de la temperatura del aire que busca la bisección, no el de la
consigna que recibe el termostato. Donde la temperatura radiante media de una zona era alta, la temperatura del aire
de la consigna de calefacción se quedaba en 10 °C y la consigna era (10 + TRM)/2, más alta que la del modelo. El autor
eligió el 2026-11-18 la opción (c), la recomendada: aplicar `temperature_range` a la consigna del termostato (la
temperatura operativa).

**El cambio** (`accim/sim/comfort_hooks.py`): con `tr_mode='zone'`, la bisección busca la temperatura del aire entre
2·10 − TRM y 2·40 − TRM (de −5 a 55 °C con 25 °C de radiante media), de modo que la consigna (aire + TRM)/2 queda
entre 10 y 40 °C, como con `'equal_air'`. La incógnita sigue siendo la temperatura del aire, `tolerance_k` sigue siendo
la anchura del intervalo de esa temperatura y el rango por defecto no cambia. Una consigna en un límite es exactamente
el límite (la media de la temperatura del aire en el límite y la radiante podría diferir de él en un error de
redondeo), y `saturated()`, `SETsaturated_<zona>` y el aviso hablan ya de las consignas del termostato con los dos
valores de `tr_mode`. El SET de pythermalcomfort se calcula sin los límites de sus entradas, así que se puede evaluar
fuera de 10–40 °C: lo he comprobado con temperaturas radiantes de −10 a 60 °C (9000 combinaciones de humedad,
velocidad del aire, actividad, ropa y postura). Es finito en todo el rango y crece con la temperatura del aire, salvo
pequeños descensos locales (0,014 K como mucho) que ya existían dentro de 10–40 °C.

**Lo que cambia en las dos semanas de los tests** (el modelo de ejemplo en Sevilla, EnergyPlus 25.1): ninguna consigna
llega a un límite (antes, todas las horas de enero y el 62–64 % de las de julio). La consigna de calefacción de la zona
sin consigna mínima baja de 17,5 a 15,0 °C de media en enero (de 18,3 a 14,8 °C en las horas ocupadas), y en julio de
19,8 a 18,8 °C en las dos zonas; la otra zona sigue en su mínimo de 18 °C en enero. Las zonas están muy por encima de
esas consignas en esas semanas (la temperatura operativa no baja de 22,6 °C en enero), así que sus temperaturas apenas
cambian: la refrigeración cambia un 0,3 % como mucho, y las horas ocupadas dentro de la banda causal son 60 y 56 en
enero (60 y 58,2 antes; la zona 2 sale por arriba, cerca del límite superior) y las mismas en julio. La calefacción del
VRF del modelo de ejemplo, que funciona unas pocas horas con las zonas por encima de 22 °C (no lo he investigado), pasa
de 5,0 a 14,5 kWh en enero.

**Los tests**: nuevos, el rango de la bisección y las consignas en sus límites, exactas (con un SET que es la media de
las temperaturas, y con una radiante de −9,91 °C, con la que la media da 15,999999999999998 en vez de 16), y la
consigna de calefacción del estándar 24 con las entradas de enero y 25 °C de radiante (15,0 °C; antes, 17,5). Cambian
el test de A6 (con `tr_mode='zone'`, la consigna en el límite es 16 °C), el de los objetos People (su zona 2, con 0,8
clo y 31 °C de radiante, avisa ahora de que su consigna es 15,73 °C; antes era 20,5) y los del estándar 24 con
EnergyPlus: ninguna consigna en un límite en las dos semanas, la temperatura del aire de calefacción por debajo de 10
°C en todos los pasos de enero y en la mayoría de los de julio, los máximos de enero de las diferencias con el SET de
Pierce medidos de nuevo (0,190 y 0,205 K), y con el rango desde 18 °C, la consigna en el límite es 18 °C.

**Lo que queda**: las simulaciones del estudio de validación de F3 (entrada de `TODO.md`), con este rango; las pruebas
del 12 y el 13 de noviembre se hicieron con el anterior.

## 66. Las medias de EnergyPlus con ficheros climáticos de 366 días (E1)

Era lo que quedaba de E1 (§64): `accim.sim.preview` exigía un EPW de 365 días, y según el código de EnergyPlus (lee
los días anteriores al periodo de simulación por posición de línea en el EPW) los años bisiestos podían desplazar un
día esas medias. Lo he medido con EnergyPlus 25.1, con el modelo de ejemplo y un EPW de Sevilla con el 29 de febrero
añadido (el 28 de febrero más 10 K, para que se note qué días lee):

- **Si la cabecera del EPW dice que observa años bisiestos** (*LeapYear Observed* `Yes`, en la línea
  `HOLIDAYS/DAYLIGHT SAVINGS`), EnergyPlus no simula los modelos adaptativos de los objetos People, que el ACCIS
  necesita: se para antes de la simulación con el error grave «AdaptiveComfort Reporting does not work correctly with
  leap years in weather files». Pasa con 366 días y también con 365, sea cual sea el año del periodo de simulación.
  Ahora `energyplus_running_means` y `compute_setpoints` dan un `ValueError` que lo explica.
- **Con 366 días y `No` en la cabecera**, EnergyPlus simula un año de 365 días, en 2023 y en 2024, con los datos de
  las fechas de los días simulados (sin el 29 de febrero). Pero lee los días anteriores al periodo por su posición en
  el fichero, contando 365 días: desde marzo, los 30 días de PMOT y los 7 de RMOT del primer día son un día anteriores
  a sus fechas (entra el 29 de febrero y sale el día anterior al periodo), y en los primeros días de enero lee el
  final del fichero sin su día 366 (el 30 de diciembre en lugar del 31). T0 de `te_ref_nl` lo lee del `Schedule:File`
  de 8784 horas por fechas. El preview hace ahora lo mismo; antes daba un `ValueError` con cualquier EPW de 366 días.
- **Con 365 días y un periodo en un año bisiesto** (2024), EnergyPlus simula 365 días sin el 29 de febrero, y las
  medias coinciden con las del preview (1e-15).

**Los tests**: unitarios con un EPW de 366 días cuya temperatura es la posición de cada día (qué días entran en cada
media) y con la cabecera `Yes`, y con EnergyPlus 25.1: el EPW de Sevilla con el 29 de febrero desde el 5 de marzo
(en 2002 y en 2024) y desde el 5 de enero hasta el 10 de marzo (medias a 1e-9 y consignas a 1e-4), `te_ref_nl` desde
el 25 de febrero, y con `Yes`, EnergyPlus parado antes de simular (con 366 y con 365 días).

## 67. El check 4 con las condiciones `'hvac_off'` y `'hvac_on'` de los regímenes (B2)

Era una entrada P2 de `TODO.md`: `compute_setpoints` no podía evaluar las condiciones `'hvac_off'` y `'hvac_on'` de
los regímenes del modelo personalizado, porque dependen del sistema de climatización en el paso de tiempo anterior,
así que el check 4 de `verify_accim_simulation` no comprobaba las zonas que las tenían.

**El cambio**: `compute_setpoints` tiene el argumento `hvac_off`, si el sistema de la zona estaba apagado en el paso
anterior a cada paso de tiempo (lo que el EMS calcula como NoH_NoC_reqs). Con él, el intérprete de Erl evalúa la cadena
de regímenes como el EMS. El check 4 lo saca de la simulación, solo con salidas a paso de tiempo (con salidas horarias
no comprueba esas zonas, porque el régimen puede cambiar de un paso al siguiente):
- donde las salidas de las baterías del VRF de la zona (o la carga de su termostato) del paso anterior son 0, el
  sistema estaba apagado;
- donde no lo son, en el primer paso y si el modelo no da esas salidas, toma el estado del régimen que reporta el EMS.
  Así comprueba las consignas de ese régimen y el régimen frente al resto de condiciones (el resumen dice qué ha
  hecho).

**Lo que se vio**: la primera versión tomaba el sistema como encendido donde esas salidas no eran 0, y daba 2
discrepancias por zona en el modelo de ejemplo en modo mixto (3 de junio a las 06:30 y 07:10). La batería de
calefacción había dado 119 W de media en el paso anterior, pero el EMS eligió el régimen del sistema apagado. Los
sensores del EMS leen el valor del último paso de tiempo del sistema, que EnergyPlus acorta cuando el sistema lo
necesita, así que la media del paso solo dice con seguridad que estaba apagado cuando es 0. El check 2 (las ventanas)
usa esas salidas como exactas, y podría dar falsas discrepancias por lo mismo (no ha salido ninguna); queda una entrada
nueva en `TODO.md`.

**Los tests**: unitarios de `compute_setpoints` con `hvac_off` (el régimen de cada paso con `'hvac_off'` y `'hvac_on'`,
las consignas de cada régimen, las medias horarias y los errores) y del estado deducido del régimen, y con EnergyPlus
25.1: modo mixto del 3 al 5 de junio con tres regímenes, con las salidas de las baterías, sin ellas y con salidas
horarias. Con las salidas, el check 4 no da ninguna discrepancia en los 432 pasos; si después de simular se cambia
`'hvac_off'` por `'hvac_on'` en el modelo, da más de 100 discrepancias del régimen en cada zona.

## 68. El gancho del ATHB con la actividad y la velocidad del aire de los objetos People (A4)

Era una entrada P2 de `TODO.md` (hallazgo A4-2 de v04): `met` y `air_speed` del gancho del ATHB eran siempre los del
gancho, aunque los objetos People del modelo tuvieran otra actividad o velocidad del aire (las que EnergyPlus usa para
las ganancias internas). Los ganchos del SET ya los leían desde F1.

**El cambio** (`accim/sim/comfort_hooks.py`): con `met=None`, el gancho lee en cada paso de tiempo el nivel de
actividad del objeto People de cada zona (su horario, en W/persona, entre `MET_ACTIVITY_LEVEL`, 104,76 W/met), con el
sensor `ATHB_Act_<zona>`. Con `air_speed=None`, lee su horario de velocidad del aire (`ATHB_Vel_<zona>`) y lo convierte
en velocidad relativa con la actividad de la zona, como pythermalcomfort (la nueva `relative_air_speed()`, que usa su
`v_relative`; en pythermalcomfort 4.8.1 la de `pythermalcomfort.utilities` está obsoleta y hay que tomarla de
`pythermalcomfort.environment`). El metabolismo y la ropa adaptados de las salidas son los de cada zona. En un paso con
actividad 0 el gancho no da consignas a esa zona, y avisa una vez por zona si la actividad o la velocidad relativa
quedan fuera de los rangos de ISO 7730.

**Los tests**: unitarios con un controlador simulado (consignas, ATHB_PMV, metabolismo y ropa adaptados de cada zona,
actividad 0, sensores sin valor, avisos) y de los sensores que añade `apply_athb_setpoints`, y uno con EnergyPlus
25.1: tres días de julio del modelo de ejemplo (110,7 W/persona, 1,057 met, y 0,137 m/s, 0,154 m/s de velocidad
relativa), cuyas consignas son las de la bisección con esas entradas y no las de las entradas por defecto del gancho
(1,1 met y 0,1 m/s).

## 69. Los `Schedule:File` de accim con EnergyPlus 9.4 y 9.6 y horario de verano (hallazgos A22 y A26)

Era una entrada P2 de `TODO.md`: los IDD de EnergyPlus 9.4 y 9.6 no tienen el campo *Adjust Schedule for Daylight
Savings* en `Schedule:File`, así que, según su código, EnergyPlus desplaza una hora los valores de los CSV de accim (T0
de `te_ref_nl` y la ropa en función de la temperatura exterior) mientras el horario de verano está activo. Estaba
documentado pero no medido.

**Lo medido**: EnergyPlus 9.4 y 9.6 están instalados en el servidor. Con el modelo de ejemplo de 9.6 (que tiene
`RunPeriodControl:DaylightSavingTime` del último domingo de marzo al último de octubre), el modelo personalizado con
`te_ref_nl` y el EPW de Sevilla, del 14 al 16 de julio, cada hora del `Schedule:File` toma el valor de la hora
siguiente del CSV: la última hora de cada día lee el T0 del día siguiente. Del 14 al 16 de enero no hay desfase, ni
tampoco con EnergyPlus 25.1 en ninguno de los dos meses (accim escribe el campo como `No`).

**El cambio** (`accim/sim/schedule_files.py`): `write_schedule_file` avisa cuando el IDD del modelo no tiene ese campo
y el modelo tiene horario de verano. Eso ocurre si tiene un objeto `RunPeriodControl:DaylightSavingTime` o si su
RunPeriod usa el periodo del fichero climático y el EPW lo tiene (la nueva `daylight_saving_period`). `AddAccis`,
`modify_accis` y `set_pmv_input_parameters` le pasan el EPW. No he desplazado el CSV en ese periodo, que era la otra
opción del TODO: el periodo depende de las fechas de cada modelo y del año del periodo de simulación, y los CSV se
comparten entre modelos con los mismos valores.

**Los tests**: unitarios del aviso (con el objeto, con el periodo del EPW y sin ninguno) y de que `modify_accis` y
`set_pmv_input_parameters` pasan el EPW, y con EnergyPlus 9.6 y 25.1, cada uno en un proceso nuevo con su IDD: con 9.6,
`AddAccis` avisa una vez y los valores de julio son los de la hora siguiente; con 25.1, sin aviso y sin desfase.

## 70. Rutas relativas para los `Schedule:File` de accim (decisión 7 de la revisión)

Era una entrada P2 de `TODO.md`: accim escribe la ruta absoluta de los CSV de los `Schedule:File` (T0 de `te_ref_nl`,
tarea H2, y la ropa en función de la temperatura exterior, tarea H6), así que un modelo movido a otra carpeta u otro
ordenador no los encuentra. El autor aceptó el diseño que propuse al terminar la tarea anterior ("Sí, sigue"): una
función que convierte las rutas a relativas, que no se aplica por defecto ni toca `AddAccis`, y que los ejecutores de
accim vuelvan absolutas las rutas de las copias que simulan.

**Lo medido** con EnergyPlus 25.1, antes de cambiar nada, con un modelo de dos días cuyo `Schedule:File` tenía una
ruta relativa y que moví junto con su CSV:
- EnergyPlus, lanzado desde otra carpeta, encuentra el CSV junto al IDF.
- Si la carpeta actual tiene un fichero con la misma ruta, EnergyPlus lee ese: busca primero en la carpeta actual y
  luego en la del IDF.
- `run_ep` fallaba con los dos backends (`Schedule:File="PROBE", File Name: "probe.csv" not found`), aunque se
  ejecutara en la carpeta del modelo y del CSV: eppy simula la copia `multi_runs/idf_<n>/in.idf` desde una carpeta
  temporal, y el backend de la API simula la copia `in.idf` de otra carpeta temporal.
- El módulo paramétrico también fallaba: besos simula en una carpeta propia (`~/.besos_*`) y da un
  `CalledProcessError`.

**El cambio**:
- `accim/sim/schedule_files.py`: `relative_schedule_files(idf, folder=None)` da a los `Schedule:File` cuyos ficheros
  están en la carpeta del modelo o en sus subcarpetas la ruta relativa a ella, con `/`; los demás conservan la ruta
  absoluta, con un aviso. `absolute_schedule_files(idf, folders=None)` hace lo contrario: busca cada ruta relativa en
  la carpeta actual y luego en la del modelo (el orden de EnergyPlus), o en las carpetas que se le den, y deja igual
  las que no encuentra. Las dos aceptan un modelo de eppy o la ruta de un IDF, que leen con `load_idf` y vuelven a
  guardar solo si cambia alguna ruta.
- `run_ep` (los dos backends), `run_simulation` del backend de la API, `SimulationBase.__init__` del módulo paramétrico
  e `identify_variable_key_pattern` dan las rutas absolutas a los modelos que simulan. Los IDF conservan sus rutas
  relativas.
- accim sigue escribiendo rutas absolutas, así que los IDF de salida no cambian. La sección 4.6.2 (nueva) de la
  documentación lo explica, y las 4.2.2 y 4.8 la enlazan.

**Los tests**: unitarios de las dos funciones, y con EnergyPlus 25.1 un modelo movido con sus CSV (uno en la carpeta y
otro en una subcarpeta, con `/`): EnergyPlus directo desde otra carpeta (también con un fichero del mismo nombre en la
carpeta actual), `run_ep` con los dos backends, el módulo paramétrico (con `te_ref_nl` y su CSV) e
`identify_variable_key_pattern`. Cada test con `run_ep`, con el paramétrico o con `identify_variable_key_pattern` repite
la simulación con la conversión desactivada y comprueba el error de antes.

## 71. La diferencia entre los backends EMS y API: las copias de eppy

Era una entrada P2 de `TODO.md` del 2026-11-12: con los modelos de `add_accis_to_idf`, las salidas que no eran del EMS
diferían en los últimos dígitos entre EnergyPlus con el IDF (el EMS) y el backend de la API (hasta 5e-10 K y 5e-3 J en
dos días de julio). Con los IDF de salida de `AddAccis` no pasaba. El 2026-11-12 se habían descartado tres hipótesis
sobre las primeras ejecuciones de los programas.

**Lo medido** con EnergyPlus 25.1 y el modelo del test de A24, con todas las salidas en un SQLite (todos sus dígitos) y
los días de diseño y de calentamiento informados:
- Las salidas del EMS, los valores de los cuatro actuadores en cada paso informado y los tamaños de los componentes
  eran idénticos.
- La primera diferencia estaba en el refrigerador de la unidad interior de una zona, en el primer paso del
  calentamiento del primer día de diseño.
- Cada backend daba lo mismo dos veces, y el EMS daba lo mismo con `energyplus.exe` que con la librería de la API en un
  proceso de Python.
- La traza del EMS (EDD, `Verbose`) y las llamadas del controlador coincidían en todas, salvo 15 del arranque de la
  simulación, en las que EnergyPlus ejecuta los programas Erl pero no los callbacks. Fijar o soltar los actuadores de
  la API antes de ese arranque no cambió ningún dígito.

**La causa**: los dos backends simulan una copia que escribe eppy, y eppy convierte los números en floats al leer y
escribe los de más de 18 caracteres con 7 cifras significativas (`'%e'` en `EpBunch.__repr__`). Eso recorta cuatro
coeficientes de las curvas de las unidades interiores del VRF de accim (`-0.000010819418650677` pasa a
`-1.081942e-05`). La copia de eppy simulada con el EMS da exactamente los resultados de la API, y `run_ep` con el
backend EMS también. Los tests comparaban EnergyPlus con el IDF frente a la API, por eso parecía una diferencia entre
backends. Los IDF de salida de `AddAccis` ya se escriben desde el texto releído por eppy, así que ya tienen los
coeficientes con 7 cifras y no se veía la diferencia.

**El cambio**:
- `accim.sim.accis.numbers_as_text()`: un contexto en el que eppy no convierte los números (su `convertallfields` no
  hace nada), así que la copia conserva el texto de los números del fichero. No escribo los números con todos sus
  dígitos porque EnergyPlus no lee todos los números como el float más cercano: medido con 9.4, 9.6, 25.1 y 25.2, 11
  de 31 números largos (como los escribe Python) quedan a un bit, y `1.7976931348623157e+308` da infinito.
- `run_ep` (backend EMS) y `run_simulation` (API) leen en ese contexto los modelos cuyas copias simulan. Ahora los dos
  backends y EnergyPlus con el IDF dan lo mismo, dígito a dígito, también en el calentamiento.
- La misma causa explicaba los «errores de redondeo» de los termostatos de confort de las consignas basadas en el PMV.
  Los tests de los dos backends de A24, PMV, aPMV, ePMV y Método C comparan ahora todas las salidas exactamente, en
  vez de con 1e-6. La sección 4.9 de la documentación lo explica.
- `AddAccis` y el módulo paramétrico no cambian: si los IDF de salida deben conservar todos los dígitos de las curvas
  es una pregunta para el autor (`notes/questions.md`), con una entrada P3 en `TODO.md`.

**Los tests**: el nuevo `tests/core/test_numbers_as_text.py` comprueba que la copia tiene los campos del fichero, y que
`run_ep` con los dos backends da exactamente lo de EnergyPlus con el IDF; sin el contexto, los resultados difieren
(dentro de 1e-6).

Los tests de `run_ep` con el backend de la API (el nuevo y el de los `Schedule:File` de la sección 70) ahora la
ejecutan en un proceso propio: `processes=1`, y sus controles en un script en otro proceso. Con `processes=0`, la
librería de la API se quedaba cargada en el proceso de pytest, y la primera llamada de numba (pythermalcomfort) de un
test posterior (`test_people_set_inputs.py`) lo tumbaba con una violación de acceso. La primera batería completa de
esta tarea se cayó así a los 24 minutos; es el conflicto ya conocido de `prepare_hooks`.

## 72. accim conserva todas las cifras de los números de los modelos que escribe

Respuesta del autor a la pregunta de la sección 71 ("Sí, hazlo", opción b): `AddAccis` y el módulo paramétrico
conservan todas las cifras. Antes, eppy escribía los IDF de salida de `AddAccis` (desde el texto releído de cada
modelo) y las copias del paramétrico con 7 cifras significativas en los números de más de 18 caracteres.

**El cambio** (`accim/sim/accis.py` y los sitios que escriben modelos):
- `numbers_with_all_digits()`: un contexto en el que eppy escribe los números con todas sus cifras (su
  `scientificnotation` no hace nada).
- `numbers_as_text(only_wide=True)`: solo conservan su texto los números que eppy reescribiría como otros números; los
  demás se convierten como siempre, así que el código que lee los campos como números funciona igual.
- `AddAccis` escribe el texto de cada modelo y sus IDF de salida con todas las cifras, y relee el modelo con
  `only_wide`.
- El módulo paramétrico hace lo mismo con sus copias de seguridad, las copias que leen sus procesos de trabajo y las
  que simula besos (con `besos.eplus_funcs.run_building` parcheado), y también con las simulaciones de prueba.
- También escriben todas las cifras la GUI (consignas PMV), las funciones de `accim.utils.editing` con ruta y
  `accim.sim.chile_funcs`. Las de `accim.sim.schedule_files` con ruta leen el modelo como texto, porque solo cambian
  rutas.

**Lo medido**: los IDF de entrada también tenían números así: el modelo de ejemplo (`2.23467901234568E-07`) y los de
oficina de OpenStudio (`0.00299999999999999`), que los IDF de salida tenían como `2.234679e-07` y `0.003`. Ahora el IDF
de salida de `AddAccis` da exactamente los resultados del modelo de `add_accis_to_idf` con los mismos argumentos.

**El golden master** se ha reescrito a propósito: cambian 18 ficheros, los 14 con las curvas del VRF y 4 de los modelos
de oficina con su HVAC. Tienen el mismo número de líneas, y solo cambian esos números, comprobado línea a línea: los
cuatro coeficientes (407 veces cada uno) y los de los IDF de entrada.

**Los tests**: el modo `only_wide`; `AddAccis` frente a `add_accis_to_idf` (idénticos, y sin los dos contextos no lo
son); y la copia que simula besos en el paramétrico conserva las cifras (y sin los contextos no).

## 73. El estándar de confort 24 con el backend EMS: el respaldo del EMS

La entrada P2 de `TODO.md` de la tarea F1 (la vía (a) de la propuesta A6 de v03), hecha en la sesión autónoma de la
tarde. El estándar 24 es un hook del backend de la API de Python; sin él, el modelo tenía las consignas del estándar de
confort de sus zonas, así que `run_ep` lo rechazaba con el backend EMS.

**El cambio**:
- `apply_sun2026_setpoints(..., ems_fallback=False, ems_relaxation=None, ems_slope=None)`: con `ems_fallback=True`,
  cada zona recibe una realimentación de sus consignas sobre la SET del modelo de Pierce de EnergyPlus del paso
  anterior (el módulo nuevo `accim.sim.ems.set_feedback`: el sensor `SET_Pierce_<zona>` y el programa
  `SetSETFeedback_<zona>`, que `RunACCIS_<zona>` ejecuta justo antes de `ApplyHookSetpoints_<zona>`). Necesita
  `tr_mode='zone'` y que no haya `air_speed_heating`.
- El programa solo actúa si ningún hook ha dado las consignas del paso. Estima cada consigna como la temperatura
  operativa cuya SET sería la consigna de SET si la SET creciera 1 K por K de temperatura operativa (`ems_slope`), y
  mueve la consigna la mitad del camino hacia esa estimación (`ems_relaxation`, 0,5). También da las salidas del hook
  (`SET_`, `TSV_causal_`, `HoursInCausalBand_` y `SETsaturated_`) con la SET de EnergyPlus.
- `run_ep` y el backend de la API ya no rechazan ni avisan por las zonas con la realimentación.
- El mensaje del error de `AddAccis` con el estándar 24 apunta a `ems_fallback=True`. `AddAccis` sigue sin escribir el
  estándar 24: es la pregunta abierta del 18 de noviembre en `notes/questions.md`.

**Por qué no el lazo de la propuesta**: con pythermalcomfort, la SET crece entre 0,66 y 4,0 K por K de temperatura
operativa (1,27 de mediana). El lazo de la propuesta (una ganancia de 0,8 sobre la consigna anterior) no converge por
encima de 2,5 K/K y, al integrar el error, deriva mientras la zona flota entre las consignas. La estimación no depende
de la consigna anterior, así que no deriva, y converge hasta 4 K/K con los valores por defecto. Una primera versión
(ganancia 0,5 sobre la propia estimación) dejaba la consigna lejana a mitad de camino: 4,2 K por encima del hook.

**Lo medido** (EnergyPlus 25.1, modelo de ejemplo en Sevilla, una semana de julio y otra de enero, frente a las
consignas del hook):
- En julio, las consignas de refrigeración quedan de media entre +0,01 y +0,02 K (0,26 K en valor absoluto) y las de
  calefacción, entre +0,40 y +0,42 K.
- En enero, con las zonas lejos de ambas consignas, quedan a −0,88 K y +2,2 K: la consigna lejana es una extrapolación.
- La temperatura operativa queda entre 0,21 y 0,22 K por debajo en julio y entre 0,01 y 0,02 K en enero.
- Las horas ocupadas dentro de la banda: 33,5 y 35,3 h frente a 28,5 y 34,3 h en julio; 60 y 52 h frente a 60 y 57,5 h
  en enero.

**Los tests**: los objetos, el orden de los programas, las líneas y los argumentos (comprobados antes de cambiar el
modelo). Con EnergyPlus: `run_ep` con el backend EMS sin avisos; el backend de la API sin el hook da exactamente sus
resultados; con el hook, el modelo con el respaldo da exactamente los del modelo sin él; y las consignas y la
temperatura operativa quedan cerca de las del hook.

## 74. C2: las desviaciones de la tabla E.1 de la peor semana, mes o año como restricción

La entrada C2 de `TODO.md`. `deviation_constraint_bound` solo daba la cota del criterio anual. Los criterios semanal y
mensual comparan las horas fuera de rango de cada semana o mes con sus propias horas ocupadas, dos salidas que un
reductor de besos no recibe juntas, así que se comprobaban después de las simulaciones.

**El cambio**:
- `WorstPeriodDeviation` (en `accim.parametric_and_optimisation.objectives`) es un lector de besos para las
  restricciones de `set_problem`, con la cota `'<=0'`. besos pasa a cada restricción todos los resultados de la
  evaluación, así que el lector lee de la propia evaluación las horas fuera de rango (`Hours Above Upper Limit_<zona>`
  o `Hours Below Lower Limit_<zona>`) y las horas ocupadas (`Occupied Hours_<zona>`; para el edificio, la suma de las
  zonas). No hace falta una primera simulación.
- Devuelve el mayor exceso, en horas, sobre la desviación de la tabla E.1 de cada semana natural (de lunes a domingo,
  con el tipo de día de EnergyPlus, *Site Day Type Index*), cada mes natural o el periodo de simulación.
- Su `setup` añade al modelo del evaluador las salidas que lee (diarias, mensuales o del periodo) y lee los periodos
  de dimensionado y el `RunPeriod` del modelo. Las filas del periodo son las que siguen a las de los periodos de
  dimensionado, que EnergyPlus simula antes, con o sin los 29 de febrero de un año bisiesto (EnergyPlus se los salta
  si el fichero climático no los tiene). Con otras filas, un `ValueError`.
- Cada evaluador de `run_optimisation` recibe su propia copia del lector y la prepara con su modelo, también como
  `add_output` (besos no prepara los `add_outputs`). `run_parametric_simulation` no puede leerlo (un `ValueError`).
- Cada periodo se mide con sus propias horas ocupadas, también las semanas y meses que el periodo no cubre enteros.
- `period_deviations` y `calendar_weeks` (en `accim.data.postprocessing.long_term_discomfort`) dan las mismas
  desviaciones después de las simulaciones.

**Lo medido antes de escribirlo** (EnergyPlus 25.1, modelo de ejemplo, del 20 de junio al 10 de agosto): 52 filas
diarias, 3 mensuales y 1 del periodo, más 4 de cada antes con los 4 días de diseño simulados. *Site Day Type Index*
vale 1 el domingo y 7 el sábado (5 el jueves 20 de junio de 2002), y 9 y 10 en los días de diseño de verano e invierno.

**Los tests**: las semanas naturales frente a `datetime.isocalendar`; `period_deviations` frente a `deviation_check`,
periodo a periodo; el lector con resultados de besos (días de diseño, semanas, meses, periodo, niveles, errores y una
copia por pickle); su `setup` con el modelo de ejemplo; una evaluación de besos con EnergyPlus y nueve restricciones,
cada una igual al mayor exceso calculado con las salidas horarias y las fechas; un periodo de 2004 que pasa por el 29
de febrero; y dos de ellas como restricciones de `run_optimisation` y una como `add_output`, con su estado de Pareto.

**La revisión antes del commit** (un workflow de cuatro revisores y un escéptico por hallazgo) encontró cinco fallos,
todos corregidos con tests: el lector semanal contaba el 29 de febrero que EnergyPlus se salta (un error, o un día de
diseño tomado como primer día del periodo); un `add_output` nunca se preparaba; el paramétrico lo reconstruía como un
lector normal (la suma de los valores diarios); un mismo lector guardaba el estado del último modelo de una
optimización de varios; y `period_deviations` descartaba las filas sin periodo.

## 75. Tres tareas que no necesitaron código: el check 2, la calefacción del VRF e IND IMAC

**El check 2 con el HVAC encendido en parte del paso anterior.** Un año del modelo de ejemplo en modo mixto
(`vrf_mm`, HVACmode 2, VentCtrl 0) no da ninguna discrepancia del check 2, y ninguna ventana se abre tras un paso con
las baterías de su zona encendidas (12 902 y 11 643 pasos así). La solución de la entrada del TODO (aceptar los dos
estados donde las baterías funcionaron) haría que el check 2 aceptase una ventana abierta tras un paso entero de
baterías encendidas, que hoy detecta y un test comprueba. Queda como pregunta para el autor; recomiendo dejar el check
como está y cerrar la entrada.

**La calefacción del VRF con las zonas calientes.** En `vrf_ac`, las ventanas del AirflowNetwork conservan el control
del modelo de entrada, y las del modelo de ejemplo se abren en su día de diseño de invierno: su horario de ventilación
(`20001`) vale 0 °C en esos días y 24 °C en el resto. El dimensionado se hace con las ventanas abiertas a −4 °C:
- cargas de diseño de calefacción de 303 y 357 kW;
- unidades interiores de 62 y 73 m³/s, baterías y unidades exteriores de 1,0 y 1,2 MW;
- ventiladores continuos de 8,9 y 10,5 kW.

Su calor mantiene las zonas entre 22,6 y 26,6 °C en una semana de enero, con la refrigeración encendida en 1007 de sus
1008 pasos. La calefacción con zonas calientes es la de los pasos en que se abren las ventanas. Con el horario a 24 °C
también en esos días, el dimensionado es de 1,5 y 1,7 kW, 0,61 y 0,79 m³/s y ventiladores de 87 y 113 W. El modo mixto
cierra las ventanas en los días de diseño y dimensiona bien. No he cambiado nada: es una entrada P1 del TODO y una
pregunta para el autor, porque afecta a todas las simulaciones del modelo de ejemplo con `vrf_ac`.

**Las consignas estáticas de IND IMAC.** El NBC de la India 2016 está en la biblioteca desde el 9 de noviembre (parte
8, sección 3, apartado 6.2 c): la recta 0,078·T + 23,25 con la media móvil de 30 días y ±1,5 K para el 90 %. La recta
es la ecuación 3 de Dhaka y Mathur (2017), cuyo texto da el ±2,72 K del 80 % de accim (aunque su tabla 7 da bandas de
esa anchura total, ±1,36 K: el artículo se contradice); el ±2,11 K del 85 % (solo en los estándares 7 y 8) es la media
de ambos. El estándar 11 (IND Dhaka) también usa la recta fuera de sus límites. El código dice que sus ecuaciones no se
aplican con medias por debajo de 15 °C, y accim aplica la recta con cualquier media. Lo he documentado (sección 4.2 y
un comentario del código) sin cambiar las consignas; el 85 % y los 15 °C quedan como pregunta.

## 76. El respaldo del EMS del estándar 24, tras su revisión

Una revisión del commit del respaldo (§73), con un workflow de cuatro revisores y un escéptico por hallazgo, encontró
tres fallos:
- **Los pasos sin consignas del gancho.** Cuando el gancho no daba consignas a una zona en un paso (sin valores de sus
  sensores, o con actividad nula), el indicador `HookSetpoints_<zona>` seguía en 0 y el respaldo ponía las consignas, así
  que el modelo con respaldo y gancho no daba exactamente los resultados del modelo sin respaldo. Ahora el gancho pone
  el indicador a −1 en esos pasos (`ApplyHookSetpoints_<zona>` solo aplica con 1 y lo devuelve a 0, y el respaldo solo
  actúa con 0), y el respaldo tampoco actúa con actividad nula, como el gancho (hallazgo A5), también con el backend EMS.
- **Docstrings desfasados.** `run_ep`, el backend de la API, `hook_setpoints` y la sección del ATHB seguían diciendo que
  todo modelo con `ApplyHookSetpoints_<zona>` necesita el gancho. El mensaje del gancho ausente apunta también a
  `ems_fallback=True`.
- **La medición.** La hice con un modelo de categoría III y sin el mínimo de 18 °C de la zona 1, y la comparé con las
  cifras del gancho de la sección 4.9.3, que son de otro modelo. Repetida con el mismo modelo: en julio, refrigeración
  +0,00 y +0,02 K y calefacción +0,41 y +0,42 K; en enero, refrigeración −0,88 y −0,87 K y calefacción +2,2 K en la zona 2
  (la 1, en su mínimo); horas en la banda 33,5 y 35,5 frente a 27,8 y 34,3 en julio, y 60 y 53,5 frente a 60 y 56,0 en
  enero (las del gancho, ahora iguales a las de la sección).

**Los tests**: los programas del respaldo y de `ApplyHookSetpoints` en el intérprete de Erl (indicador 0, −1 y actividad
nula) y el −1 del gancho; los tests de los ganchos y del estándar 24 (92, con EnergyPlus) y la suite completa (2237).

## 77. Las cuatro preguntas del 18 de noviembre, decididas por delegación del autor

El autor delegó las decisiones ("Toma las decisiones que consideres mejores y continua trabajando"). En las cuatro he
tomado la opción (a), la que recomendaba; están en `notes/decisions.md` (19 de noviembre) con su contexto:
- **Las ventanas en los días de diseño con climatización completa** (`vrf_ac` y `ex_ac`): se cierran en los días de
  diseño, como en el modo mixto, y el resto de días conservan la ventilación natural del modelo. Es lo que sigue, con el
  golden master reescrito a propósito y las medidas del modelo de ejemplo repetidas.
- **El check 2** se queda exacto, con una nota en su documentación; se cierra la entrada del TODO.
- **Las consignas estáticas de IND IMAC** no cambian.
- **`AddAccis` con el estándar 24**: en dos pasos hasta que el estudio de F3 lo necesite en estudios paramétricos.

Además, las decisiones provisionales del 18 (el respaldo del estándar 24 y C2) quedan aceptadas.

## 78. Reanudar una optimización solo con el mismo problema

La revisión de C2 encontró un fallo anterior: la firma de los checkpoints de `run_optimisation` no incluía el problema.
Al reanudar con otros objetivos, restricciones, cotas, parámetros o `add_outputs`, se reutilizaban los casos calculados
con los antiguos: con los mismos nombres, sus valores viejos sin aviso; con otros nombres, columnas vacías, ningún caso
reutilizado quedaba en el frente de Pareto y `keep_sim_files='non-dominated'` borraba sus carpetas.

**El cambio**: la firma incluye ahora el problema (`_problem_signature` y `_reader_signature` en `main.py`): los
nombres y rangos u opciones de los parámetros, lo que lee cada lector de objetivos, restricciones y `add_outputs` (y el
módulo y nombre de su reductor, y la zona, salida, periodo y nivel de `WorstPeriodDeviation`), las direcciones y las
cotas. Solo valores simples, para que el mismo problema dé siempre la misma firma. Con otro problema, la optimización
empieza de cero con el aviso de la firma; los checkpoints anteriores a este cambio también.

**Los tests**: el mismo problema reanuda y otra cota empieza de cero; la firma de un problema de besos es la misma dos
veces y cambia con otro nivel, otra cota u otro rango.

## 79. Las salidas estándar del modo mixto no cambian

La entrada P2 del TODO dejaba al autor decidir si las salidas estándar del modo mixto incluyen la temperatura del aire
exterior y la velocidad del viento de cada zona (y, con `ex_mm`, la carga a las consignas), que leen los programas de
las ventanas y que el check 2 necesita para ser exacto. Por la misma delegación, decido que no: `output_type='detailed'`
las añade, y con las salidas estándar el check 2 toma las del emplazamiento y lo dice en su resumen (en el modelo de
ejemplo, sin falsos desajustes con la velocidad máxima del viento por defecto). Añadirlas cambiaría los IDF de salida
del modo mixto y el tamaño de sus resultados. No hay cambio de código; la nota de la sección 4.6 se queda y la entrada
del TODO se cierra (`notes/decisions.md`, 19 de noviembre).

## 80. La climatización completa cierra las ventanas en los días de diseño

Con `vrf_ac`, las ventanas del modelo conservaban su control también en los días de diseño, y las del modelo de ejemplo
se abren en su día de diseño de invierno (su horario de consigna de venteo `20001` vale 0 °C esos días). EnergyPlus
dimensionaba así los VRF para el aire exterior a −4 °C entrando por ellas: unas 100 veces demasiado grandes (cargas de
calefacción de diseño de 303 y 357 kW, unidades interiores de 62 y 73 m³/s, ventiladores de 8,9 y 10,5 kW cuyo calor
mantenía las zonas templadas). Por la delegación del autor (opción (a)), la climatización completa (`vrf_ac`, `ex_ac` y
los VRF de `add_vrf_system`) cierra ahora en los días de diseño las ventanas que controlaría el modo mixto, y el resto
de días las deja con el control del modelo.

**El código**: el módulo nuevo `accim/sim/ems/design_days.py`. `close_windows_on_design_days()` añade el sensor
`DesignDay` (con su horario), un actuador por ventana (el factor de apertura de las ventanas de la AirflowNetwork,
`<ventana>_DesignDayVOF`, o el caudal de cada instancia de los objetos de ventilación natural,
`<instancia>_DesignDayFlow`), el programa `CloseWindowsOnDesignDays` (0 en los días de diseño, Null el resto) y su
calling manager. Deja fuera, con un aviso, las ventanas con un control de ventilación de los ocupantes (que se impone a
la EMS) y las que actúa la EMS del propio modelo (el actuador de accim las liberaría los demás días). En `windows.py`,
`ventilation_instances()` da los nombres que EnergyPlus pone a las instancias (`<espacio> <nombre>` para listas y zonas
de varios espacios), comprobados contra el EDD de EnergyPlus 25.1 y 9.6.

**El resultado**: en el modelo de ejemplo, 1,5 y 1,7 kW de carga de calefacción de diseño, unidades de 0,63 y 0,81 m³/s
y ventiladores de 90 y 116 W, lo mismo con los dos backends. El golden master se reescribe a propósito en 10
configuraciones (solo se añaden estos objetos).

**Las medidas**: todo lo medido con el modelo de ejemplo en climatización completa cambia. Se han vuelto a medir los
valores de 16 tests (sin aflojar ninguno: los valores medidos se sustituyen con la misma tolerancia y, donde una premisa
ya no se cumplía, se cambia el escenario) y 51 afirmaciones de la documentación, los docstrings, el CHANGELOG, el TODO y
el borrador del issue del SET de Pierce. Dos hallazgos para el autor: las ventanas del modelo de ejemplo, que conservan
su venteo por encima de 24 °C, están abiertas en casi todas las horas en que su VRF calienta; y los ganchos leen la
humedad relativa del último paso de sistema (una entrada P3 del TODO).

**La revisión**: dos revisores independientes. El del código encontró cinco defectos, todos comprobados con EnergyPlus y
corregidos con su test: los complementos de Python del modelo perdían el control de sus ventanas los días normales
(ahora un modelo con complementos o con actuadores de interfaces externas no recibe el programa, con un aviso); los
nombres que empiezan por cifra paraban EnergyPlus (ahora llevan `Win_` o `Vent_` delante); una variable o un sensor del
modelo llamado `DesignDay` chocaba o se tomaba por el de los días de diseño (ahora `DesignDay_2`...); una ZoneList con
el nombre de una zona se tomaba por ella; y con `ex_ac` las zonas con termostato sin ocupantes seguían dimensionándose
con las ventanas abiertas (ahora se cierran también). El de las cifras encontró tres entradas del CHANGELOG y algunos
textos con valores antiguos, y el test del respaldo del estándar 24 a 0,004 K de su cota (ahora fija además sus medias
medidas); todo corregido.

## 81. El estudio de validación de F3, acotado: el caso `iii_model` y `--cases study`

El 19 de noviembre, en la sesión de Claude Science sobre el artículo con Ruiji Sun, el autor decidió acotar el estudio a
lo que especifican Sun, Brager y Schiavon (2026): un único caso del modelo SET causal con la ropa, la actividad y la
velocidad del aire del propio modelo, sin ventiladores ni ropa por estaciones, sin el limitador de deriva y sin consigna
mínima de calefacción por defecto. Claude Science cambió esto último en el script y escribió la entrada de decisiones,
sin commit, y dejó el resto para el repositorio.

**El cambio**: el script `tools/indoor_adaptation_study.py` tiene el caso `iii_model` (el estándar 24 con las entradas
de los objetos People del modelo) y una selección nueva, `--cases study`, que es la de por defecto y ejecuta los cuatro
casos del estudio que tiene el script (`i_fixed`, `ii_en16798`, `ii_ashrae55` e `iii_model`); `--cases all` sigue
ejecutando todos, el resto como análisis de sensibilidad, y `--list` marca los del estudio. En el TODO, el bloque F
queda acotado (5 casos por clima, los climas y la energía relativa al modelo SET causal), F2 pasa a P3 (el estudio ya no
lo necesita) y el mensaje a Ruiji Sun ya no pregunta por los casos (iv) y (v), sino por los climas. La sección 4.7.6 de
la documentación lo explica.

**Los tests**: `tests/core/test_indoor_adaptation_study.py` comprueba los casos del estudio y las marcas de `--list`,
sin simular; los cuatro casos se probaron con dos días de julio del modelo de ejemplo.

## 82. El estudio de validación de F3 en modo mixto: los ganchos en modo mixto y el gancho del PMV

El 23 y el 24 de noviembre, en la sesión de Claude Science sobre el artículo con Ruiji Sun, el autor decidió que el
estudio tenga cinco casos (las consignas PMV ±0.5, 20/26 °C fijos, EN 16798-1, ASHRAE 55 y el modelo SET causal), que
todos se simulen en modo mixto con el control de ventilación 2, que la consigna de ventilación de los casos sin
temperatura de confort propia sea el punto medio de sus dos consignas, y que las consignas PMV salgan de un gancho nuevo,
con los termostatos de Fanger de `apply_pmv_setpoints` como plan alternativo (`notes/decisions.md`). Claude Science hizo
los cambios y los dejó en el árbol de trabajo, sin commit.

**Los ganchos en modo mixto** (`accim/sim/ems/hook_setpoints.py`). Hasta ahora `_model_zones` lanzaba un `ValueError`
si el modelo tenía el programa SetVST. Casi todo el EMS del modo mixto ya seguía las consignas del gancho, porque
`ApplyHookSetpoints_<zone>` corre justo después de SetAST: la consigna de refrigeración por debajo de la cual abren las
ventanas (`roundedACST`), la temperatura exterior mínima (`roundedAHST - MinOToffset`) y, con los controles de
ventilación 1 y 3, la consigna de ventilación (`roundedAHST + VSToffset`). Faltaba la consigna de ventilación de los
controles 0 y 2, que SetVST toma de la temperatura de confort del estándar de la zona. En los modelos en modo mixto,
`ApplyHookSetpoints_<zone>` pone ahora `HookVST_<zone>` a 1 cuando el gancho ha dado consignas en el paso (a 0 si no),
y el programa nuevo `ApplyHookVST_<zone>`, que `RunACCIS_<zone>` ejecuta justo después de SetVST, pone entonces la
consigna de ventilación en `(roundedACST + roundedAHST)/2 + VSToffset`, como hace SetVST con el estándar 0 y fuera de
los límites de aplicabilidad. `program_lines(zone, mixed_mode)` e `init_program_lines(zones, mixed_mode)` solo añaden
esas líneas con `mixed_mode=True`, así que los programas de la climatización completa son los de antes.

**El gancho del PMV** (`accim/sim/comfort_hooks.py`). `PmvSetpointHook` es una subclase de `SetSetpointHook` por
bisección: `SetSetpointHook` tiene ahora el método `_index` (el SET), que la bisección invierte, y los nombres de sus
salidas como atributos de la clase (`_index_output`, `_saturated_output`); el gancho del PMV sustituye el índice por el
PMV de pythermalcomfort (`fanger_pmv`, con la velocidad relativa del aire salvo `relative_air_speed=False`) y las
salidas por `HookPMV_<zone>` y `HookPMVsaturated_<zone>`, y comparte los sensores del gancho del SET, de modo que un
modelo no puede tener los dos. `apply_pmv_hook_setpoints` prepara el modelo como `apply_set_setpoints`. `_occupant_set`
y `set_of_results` usan el índice del gancho, así que `set_of_results` da el PMV de cada fila con un gancho del PMV.

**El script** (`tools/indoor_adaptation_study.py`). El caso `i_pmv`; `STUDY_CASES` con los cinco casos; `AddAccis` con
`--script-type` (`vrf_mm` por defecto), `--hvac-mode`, `--ventilation-control`, `--ventilation-setpoint-offset`,
`--min-outdoor-temp-offset` y `--max-wind-speed` (`accis_arguments`); la temperatura de confort del estándar de las
consignas fijas pasa a ser su punto medio, 23 °C, que es su consigna de ventilación; `block_zone_hierarchy` da a `Table`
un bloque, 'Building', con las zonas ocupadas cuyos nombres no siguen el patrón bloque:zona (con la oficina pequeña del
DOE y `--script-type ex_ac` los indicadores aún no salen: `TODO.md`); y `indicators.csv` tiene la electricidad de todo
el sistema, las horas de ventilación y el PMV de las horas ocupadas, con el PMV de referencia (el de pythermalcomfort,
como lo calcula el gancho) y con el del modelo de Fanger de EnergyPlus.

**Los tests**: `tests/core/test_comfort_hooks.py` comprueba los modelos en modo mixto, el EMS del modo mixto con el
intérprete de Erl para los cuatro controles de ventilación, el gancho del PMV y `apply_pmv_hook_setpoints`; se quitan
las dos comprobaciones del `ValueError` del modo mixto. `tests/core/test_indoor_adaptation_study.py` comprueba los cinco
casos, los argumentos del modo mixto y los bloques. Los tests que simulan con EnergyPlus no se pudieron ejecutar en el
entorno de Claude Science y quedan por ejecutar antes del commit (`DEVLOG.md`); en su lugar se simularon una semana de
enero y otra de julio de los cinco casos con el modelo del edificio del estudio en Sevilla (`notes/decisions.md`).

## 83. El estudio en modo mixto, comprobado con EnergyPlus, y los indicadores de los modelos sin bloque:zona

El mismo 24 de noviembre, una sesión de Claude Code en el servidor hizo lo que la sesión de Claude Science (sección 82)
no pudo hacer en su entorno: ejecutar los tests que simulan con EnergyPlus, añadir un test con EnergyPlus de los ganchos
en modo mixto, hacer que salgan los indicadores de los modelos cuyas zonas no siguen el patrón bloque:zona y construir
la documentación. No reabrió las decisiones del autor, no cambió los valores por defecto del script, no ejecutó las
simulaciones del estudio y no hizo el commit, que lleva también los cambios de la sección 82, hasta que el autor lo
pidió.

**Los tests que simulan.** Los cinco archivos de los ganchos y del estudio pasan enteros (99 tests, los 15 que simulan
entre ellos) con los cambios de la sección 82. La batería completa se ejecutó tres veces, cada una en un árbol de
trabajo aparte de `5032816`: con el propio commit (2263 pasan y 4 se omiten: el de EnergyPlus 26.1, que no está
instalado, y los tres de `test_morphing.py` que necesitan el jar del Future Weather Generator), con los once archivos
del 24 de noviembre (2276 pasan y se omiten los mismos 4) y con los de esta sección (2284 pasan y se omiten los mismos
4). Ningún test falla por los cambios del 24 de noviembre, así que no hubo nada que corregir en ellos.

**Los ganchos en modo mixto, con EnergyPlus** (`tests/core/test_comfort_hooks.py`). El test nuevo,
`test_the_windows_of_mixed_mode_follow_the_setpoints_of_the_hook_in_energyplus`, simula dos días de julio del modelo de
ejemplo en Sevilla con `vrf_mm`, el modo HVAC 2 y un desplazamiento de la consigna de ventilación de −0.5 K, con los
ganchos del estándar 24, del PMV y del ATHB y con los controles de ventilación 2 y 1 (seis simulaciones, de 25 a 60 s
cada una). Comprueba lo que deciden los programas EMS del modo mixto, paso a paso, con los valores que leen sus
sensores (el test los copia a salidas, porque los sensores de las baterías leen el último paso de sistema del paso
anterior y las salidas son medias del paso):

- El gancho da sus consignas en todos los pasos, y la consigna de ventilación es el punto medio de las dos consignas de
  la zona más el desplazamiento con el control 2 (y no la temperatura de confort del estándar de la zona) y la consigna
  de calefacción más el desplazamiento con el control 1.
- Las horas de ventilación de cada paso son exactamente las que decide `ApplyAST_<zone>` (zona ocupada, baterías
  apagadas, temperatura operativa por encima de la consigna de ventilación, por debajo de la de refrigeración y por
  encima de la exterior, y los límites de temperatura exterior y de viento). Por tanto la zona no ventila por encima de
  la consigna de refrigeración del gancho ni con una batería encendida, y en cada simulación hay pasos ocupados de las
  dos clases.
- La zona ventila en algunos pasos (de 21 a 92 de sus 144 pasos ocupados), y en ellos, y solo en ellos, EnergyPlus abre
  sus ventanas: 13.6 renovaciones por hora o más, frente a 0.28 como mucho en los demás.

Los días son los que hacen que las zonas de cada gancho ventilen y se refrigeren: 2 y 3 de julio para el estándar 24 y
el ATHB, y 4 y 5 de julio, más frescos, para el PMV, cuya consigna de refrigeración ronda los 27 °C (el 2 y el 3 de
julio su sistema refrigera en todos los pasos ocupados menos el primero de cada día y las ventanas no se abren nunca).
Para comprobar que el test detecta un fallo se anuló el programa `ApplyHookVST_<zone>`: el test del control 2 falla y
el del control 1 pasa.

**Una medida para la decisión pendiente del autor.** Mientras una zona ventila, `ApplyAST_<zone>` no toca su
termostato, que conserva las consignas del último paso sin ventilación. Con las consignas PMV (consignas de calefacción
de 24.0 a 25.7 °C y aire exterior de 16 a 25 °C mientras las zonas ventilan), toda la calefacción de esos dos días de
julio (7.7 y 9.3 kWh en las dos zonas con el control 2; 41.5 y 53.4 kWh con el control 1) está en los pasos con las
ventanas abiertas (del 92 al 94 %) y en el paso siguiente a uno de ellos, en el que el EMS ve la batería encendida y
cierra las ventanas. Con el estándar 24 y el ATHB, cuyas consignas de calefacción no pasan de 20.4 °C, no hay
calefacción. Es el orden dentro de la hora que los resultados horarios del piloto de la sección 82 no dejaban ver.

**Los indicadores de los modelos sin el patrón bloque:zona** (`accim/data/postprocessing/indoor_adaptation.py`). Con la
oficina pequeña del DOE (`RefBldgSmallOfficeNew2004_Chicago.idf`, `--script-type ex_ac`), `table_indicators` se paraba
con `pythermalcomfort_set='people'` porque `Table` nombra las zonas con su bloque ('BUILDING:CORE_ZN') y el modelo y el
CSV las tienen por su nombre ('CORE_ZN'). La función nueva `_output_key` busca primero el nombre de la tabla y, si no
está, el nombre sin el bloque, tanto entre los objetos People del modelo como entre las columnas del CSV. Para las
zonas con el patrón bloque:zona no cambia nada: `indicators.csv` de dos días de julio del modelo de ejemplo (los cinco
casos del estudio) es idéntico byte a byte antes y después, y también los cinco modelos y los cinco CSV.

**El script simula el periodo pedido** (`tools/indoor_adaptation_study.py`). Arreglado lo anterior, `indicators.csv` de
la oficina del DOE salió, pero con las 48 horas de sus dos días de diseño (21 de enero y 21 de julio) en lugar del 15 y
el 16 de julio: los archivos de ejemplo de EnergyPlus solo simulan los periodos de dimensionado. La función nueva
`simulate_run_periods()` hace que el modelo simule los periodos del archivo climático y no los de dimensionado (los
cálculos de dimensionado no cambian); un modelo que ya lo hace, como el de ejemplo, no se toca. Con ella, los
resultados de la oficina son los del 15 y el 16 de julio (calefacción nula y 159, 138 y 235 kWh de refrigeración en los
tres casos probados).

**Los tests sin EnergyPlus**: `tests/core/test_people_set_inputs.py` comprueba los indicadores de una tabla hecha con
`block_zone_hierarchy` (un modelo con las zonas Core_ZN y Perimeter_ZN_1), con las entradas de los objetos People y con
entradas dadas, y falla con el código anterior; `tests/core/test_indoor_adaptation_study.py` comprueba
`simulate_run_periods()`.

**La documentación** se construye con los mismos 47 avisos que en `5032816`, ninguno del uso detallado; la sección
4.9.4 y las referencias a `pmv-hook-setpoints`, `set-setpoints` y `setpoint-limits` se resuelven. Las secciones 4.1.2 y
4.7.6 recogen lo anterior.

## 84. Las consignas del SET en el módulo paramétrico: el modelo guarda los argumentos de su gancho

El 9 de diciembre se llevaron al módulo paramétrico las consignas del SET (`apply_set_setpoints`) y las del estándar
de confort 24 (`apply_sun2026_setpoints`), que hasta entonces no se podían variar en una simulación paramétrica ni en
una optimización. El diseño se hizo como provisional, pendiente del autor, que lo dio por bueno ese mismo día al
pedir que los ganchos del ATHB y del PMV, `run_ep`, la GUI y el check 4 lo sigan (`notes/decisions.md` y
`notes/questions.md`).

**El problema.** Esas consignas no salen del EMS del modelo: las calcula en cada paso un gancho del backend de la API
de Python de EnergyPlus, un objeto de Python cuyos argumentos solo estaban en el objeto que devolvía la función que
preparaba el modelo (la entrada «A4 and A6» de `TODO.md`). El módulo paramétrico simula cada modelo con besos, que lo
escribe en un archivo temporal y lanza EnergyPlus sobre él, en procesos que leen el modelo de una copia y le aplican
los parámetros de la fila; ahí no hay por dónde pasar un objeto de Python, y los parámetros tienen que cambiar los
argumentos del gancho fila a fila.

**El modelo guarda los argumentos** (`accim/sim/ems/hook_arguments.py`, nuevo). Las dos funciones escriben ahora en
el modelo el programa EMS `HookArguments`, con una línea `set HookArg_<argumento> = <número>` por argumento. Ningún
`ProgramCallingManager` ni otro programa lo ejecuta, así que EnergyPlus lo lee y no cambia ningún resultado (se
comprobó con y sin el programa, con EnergyPlus solo y con el backend de la API). Solo se guardan números: el tipo de
gancho (1, `SetSetpointHook`; 2, `Sun2026SetpointHook`), el método, el modo de la temperatura radiante media y la
postura van por su código (`_KEPT_CODES` en `comfort_hooks.py`), y los argumentos que valen `None` no se guardan. Las
zonas y los objetos People no se guardan, porque el modelo ya los tiene. `hook_arguments_of_file` los lee del texto
del archivo, sin eppy.

**Rehacer y cambiar el gancho** (`accim/sim/comfort_hooks.py`). `SetSetpointHook.kept_arguments()` da lo que se
guarda y `from_model()` rehace el gancho; `hook_from_model` y `hook_from_file` son las funciones de uso, y devuelven
`None` si el modelo no guarda argumentos (los ganchos del ATHB y del PMV, con `kept_kind = None`, todavía no los
guardan). `modify_set_setpoints(building, check=True, **argumentos)` cambia los argumentos que no tocan ningún otro
objeto del modelo: construye el gancho con los nuevos valores para validarlos y, si no son válidos, no cambia nada. En
los modelos con el respaldo del EMS reescribe sus programas (`_kept_feedback`). No cambia `method`, `tr_mode`,
`ems_fallback` ni si una entrada se lee de los objetos People, porque eso cambia sensores, salidas y programas.

**Simular con el gancho del modelo** (`accim/sim/energyplus_api/model_hooks.py`, nuevo). `run_kept_hook_simulation`
rehace el gancho desde el archivo y simula con el backend de la API en un proceso nuevo, lanzado con `subprocess` (el
intérprete y el `sys.path` del proceso actual): un proceso solo carga la API de una versión de EnergyPlus,
pythermalcomfort tiene que llamarse antes de cargarla, un fallo dentro de la biblioteca no debe tumbar el estudio, y
los procesos de un pool no siempre pueden crear procesos con `multiprocessing`. El resultado y los avisos de la
simulación vuelven como una línea de JSON por la salida estándar, y los avisos se emiten de nuevo en el proceso que
espera.

**El módulo paramétrico** (`accim/parametric_and_optimisation`). Dos tipos de parámetros nuevos, `'set setpoints'` y
`'sun2026 setpoints'`, con el argumento `setpoints_arguments` (los argumentos de la función que prepara los modelos;
las consignas del SET no tienen valores por defecto). El constructor añade el ACCIS como con los modelos de accim y
después las consignas (`set_setpoints.py`, nuevo, tiene las comprobaciones: `check_setpoints_arguments`,
`check_buildings`, `apply_setpoints`, `check_hook_backend`, `check_parameters` y `check_plan`). Los modificadores
(`funcs_for_besos/param_set.py`, nuevo) llaman a `modify_set_setpoints(..., check=False)`: cambian un argumento cada
vez, así que no pueden comprobar que la consigna de calefacción quede por debajo de la de refrigeración; eso lo
comprueban `sampling_full_set` (descarta las combinaciones cruzadas), `run_parametric_simulation` (revisa el plan
antes de simular) y el propio gancho al construirse. Los parámetros de los ocupantes se llaman `set_met`, `set_clo` y
`set_air_speed`, y no `met`, `clo` y `air_speed`, porque los procesos de trabajo buscan el modificador de cada
columna del plan por su nombre en `params_dicts.all_params`, sea cual sea el tipo de parámetros, y esos tres nombres
son demasiado probables entre los parámetros adicionales de un estudio.

**El parche de besos** (`patches.py`). `_ensure_run_energyplus_runs_setpoint_hooks` envuelve
`besos.eplus_funcs.run_energyplus`: lee el texto de cada `in.idf` y, si tiene zonas que necesitan un gancho (las de
`ApplyHookSetpoints_<zone>` sin el respaldo del EMS), lo simula con `run_kept_hook_simulation`; si el modelo no
guarda argumentos (ATHB, PMV), lanza un error en lugar de simularlo sin sus consignas, que es lo que pasaba hasta
ahora. Los demás modelos van por besos como antes. El parche de la copia de `in.idf` lo aplica primero, para que la
copia envuelva también estas simulaciones; `_without_setpoint_hooks()` lo desactiva en las simulaciones de prueba que
solo listan las salidas disponibles.

**Lo que cuesta.** Con el gancho, los programas EMS se ejecutan en Python y el modelo se lee y se escribe otra vez en
el proceso nuevo: cada simulación tarda unos 20 s más, dure lo que dure, y más tiempo por cada día simulado. Con el
modelo de ejemplo de dos zonas (EnergyPlus 25.1, salidas horarias), un año tarda 62 s con `'set setpoints'` (la
tabla de consignas) y 6 min 9 s con el estándar 24 (bisección en cada paso), frente a 25 s con EnergyPlus solo; dos
días de julio, 22 y 51 s frente a 1.2 s (`DEVLOG.md`). Los modelos del estándar 24 con el respaldo del EMS
(`setpoints_arguments={'ems_fallback': True}`) no necesitan gancho y van a la velocidad de siempre: es la vía para
los estudios grandes y las optimizaciones de ese estándar. Buena parte de esos 20 s es eppy escribiendo el modelo
(`TODO.md`, la entrada del 9 de diciembre sobre los objetos `Schedule:Compact`), y solo con eppy 0.6.1 a 0.6.7, la
versión que instala pip hoy y con la que se midieron estos tiempos: con eppy 0.5.69, la del entorno del autor, guardar
ese modelo tarda 0.07 s en lugar de 18 a 25 s, y dos días con el gancho de la tabla, 5.4 s en lugar de 22 s
(`DEVLOG.md`). Los tiempos se vuelven a medir, por versión de eppy, con el cambio de cómo escribe accim los modelos.

**Los tests**: `tests/core/test_hook_arguments.py` (los argumentos guardados, rehacer y cambiar el gancho, y la
simulación con el gancho del modelo, con EnergyPlus) y
`tests/parametric_and_optimisation/test_set_setpoints_parameters.py` (los tipos de parámetros, las comprobaciones, el
parche de besos con EnergyPlus sustituido por funciones de prueba, y dos simulaciones paramétricas con EnergyPlus, una
por cada vía). El test con EnergyPlus del primero compara los archivos ESO dígito a dígito: son idénticos con el gancho
rehecho desde el archivo y con el objeto que preparó el modelo, con y sin el programa `HookArguments`, y con el modelo
cambiado con `modify_set_setpoints` (la consigna de refrigeración del SET de 27 a 25 °C) y el modelo preparado
directamente con ese valor. Para esas comparaciones los modelos que se leen y se vuelven a guardar se leen con
`numbers_as_text(only_wide=True)`: sin él, eppy escribe con 7 cifras los coeficientes de las curvas del VRF y el modelo
ya es otro (hasta 2.7e-10 K en las temperaturas de zona y 1.1e-3 J en las energías horarias del 15 de julio).

**Queda pendiente** (la entrada «A4 and A6» de `TODO.md`): los argumentos de los ganchos del ATHB y del PMV, el
check 4 de `verify_accim_simulation` con los argumentos guardados, y que `run_ep` y la GUI rehagan el gancho de cada
modelo.

## 85. Las consignas del SET por su punto medio y el ancho de su banda

Primera de las ampliaciones que pidió el autor el 9 de diciembre (`TODO.md`): consignas del SET que no se puedan
cruzar en los muestreos y en las optimizaciones del módulo paramétrico.

**El problema.** Los parámetros `set_cooling_setpoint` y `set_heating_setpoint` de `'set setpoints'` se cambian de uno
en uno, así que nada impedía que la consigna de calefacción quedase por encima de la de refrigeración. Con rangos que
se solapan, los planes del hipercubo latino, de Sobol y de Morris tenían filas cruzadas (que `check_plan` rechaza), y
en una optimización la evaluación de un par cruzado falla.

**La solución: otras dos coordenadas para las mismas consignas** (`accim/sim/comfort_hooks.py`).
`modify_set_setpoints` admite ahora `set_midpoint` (el punto medio de las dos consignas, en °C de SET) y `set_band`
(el ancho de la banda, en K de SET, mayor que 0). La consigna de calefacción es `set_midpoint - set_band/2` y la de
refrigeración `set_midpoint + set_band/2`, que no se pueden cruzar valgan lo que valgan los dos números. Además cada
parámetro tiene un significado propio: dónde está la banda y cuánto mide.

**Por qué el modelo guarda los dos números.** besos llama al modificador de cada parámetro por separado, solo con el
modelo: el segundo necesita el valor que puso el primero. Por eso el modelo guarda el punto medio y la banda junto a
las consignas (dos líneas más del programa `HookArguments`, que el gancho no lee), y el que no se da es el guardado o,
si no hay ninguno, el de las consignas del modelo (su punto medio o su diferencia). Así el resultado es el mismo sea
cual sea el orden de los dos cambios. Si después se cambia una consigna directamente, los dos números se borran, para
que nunca contradigan a las consignas.

**Lo que no se permite** (un `ValueError` en cada caso): dar en la misma llamada las consignas y su punto medio o su
banda; una banda que no sea mayor que 0; y usarlos con el estándar de confort 24, que define su banda con `tsv_limit`
y `set_offset`. En el módulo paramétrico, `check_parameters` (`set_setpoints.py`) rechaza un estudio que tenga a la
vez las consignas y su punto medio o su banda, porque las consignas de cada simulación dependerían del orden de los
parámetros.

**El módulo paramétrico**: los modificadores `modify_set_midpoint` y `modify_set_band`
(`funcs_for_besos/param_set.py`), los parámetros `set_midpoint` y `set_band` en `params_dicts.set_setpoints_params` y
las clases `SetMidpoint` y `SetBand` (`parameters.py`).

```python
optim.set_parameters(accis_params_dict={'set_midpoint': (22.0, 26.0),   # °C de SET
                                        'set_band': (2.0, 8.0)})        # K de SET
```

**Los tests**: en `tests/core/test_hook_arguments.py`, la banda sola, el punto medio solo, los dos en ambos órdenes
(iguales al par de consignas y a un modelo preparado con él), una consigna cambiada después y los valores no válidos;
en `tests/parametric_and_optimisation/test_set_setpoints_parameters.py`, un hipercubo latino de 12 muestras cuyo plan
acepta `check_plan` y cuyos ganchos tienen todos la consigna de calefacción por debajo de la de refrigeración, y los
errores anteriores.

## 86. La tabla de las unidades de los campos: eppy 0.6 escribe los modelos en una fracción del tiempo

Segunda de las ampliaciones del 9 de diciembre (`TODO.md`), y la primera hecha en Claude Code en el servidor del
autor, donde corre la suite entera (Windows, las cinco versiones de EnergyPlus instaladas y eppy 0.5.69).

**El problema.** eppy 0.6.1 a 0.6.7, las versiones que instala `pip` hoy, escriben las unidades de cada campo en su
comentario (`!- Maximum Value {W}`; eppy 0.5.69 escribía los comentarios sin ellas). Para escribir un objeto,
`EpBunch.__repr__` pide las unidades de todos los campos del objeto del IDD, no solo de los que tiene el objeto
(`units = [self.getunits(comm) for comm in self.objls]`), y cada `getunits` busca su campo en la lista de nombres con
`objls.index(fieldname)`: el tiempo de un objeto crece con el cuadrado del número de campos de su objeto del IDD, y el
de `Schedule:Compact` tiene 10 001 en el IDD de EnergyPlus 25.1. Guardar el modelo de ejemplo de dos zonas con el ACCIS
y las consignas del SET (561 objetos, 45 de ellos `Schedule:Compact`) tarda 34 s con eppy 0.6.7 en el servidor (Python
3.14, Windows; 18 a 25 s en el contenedor de Linux de la sección 84), frente a 0,1 s con eppy 0.5.69. Y lo pagaba cada
modelo que escribe accim: los IDF de salida de `AddAccis`, la copia que simula `run_ep` y cada modelo de una simulación
paramétrica o de una optimización, que besos escribe con eppy.

**La decisión del autor** (`notes/decisions.md`, 9 de diciembre): el código de accim sigue siendo el de eppy y besos,
para poder leerlo; la tabla de las unidades se usa por defecto, porque es más rápida y el resultado es el mismo, con un
argumento para volver a eppy tal cual.

**El ayudante** (`accim/sim/accis.py`, junto a `numbers_with_all_digits()`): el contexto
`units_from_table(idf_writer='eppy_units_table')`. Mientras está abierto, `eppy.bunch_subclass.getunits` (la función a
la que pregunta `EpBunch.__repr__`) es un objeto `_UnitsTable`, que responde con una tabla `{campo: unidades}` de cada
objeto del IDD. La tabla se hace la primera vez que eppy pregunta por un campo de ese objeto del IDD, con los datos que
el propio eppy guarda en cada objeto (`objls`, los nombres de los campos, y `objidd`, su IDD), y da lo mismo que la
función de eppy: las unidades del primer campo de cada nombre (el que encuentra `list.index`), o `None` si no tiene. Lo
que no está en la tabla se le pregunta a la función de eppy, que vuelve a su sitio al cerrar el contexto. eppy sigue
escribiendo cada modelo con su propio `__repr__`; solo cambia quién responde a «¿qué unidades tiene este campo?».

```python
with numbers_with_all_digits(), units_from_table(idf_writer):
    idf.savecopy(path)
```

- `'eppy_units_table'` (por defecto) usa la tabla; `'eppy'` es eppy tal cual, también dentro de otro contexto de la
  tabla (manda el contexto más interior).
- Con una versión de eppy que no escribe unidades (sin `getunits`, como la 0.5.69 del entorno del autor) no se
  sustituye nada.
- Las tablas se buscan por la lista `objidd` del objeto, que es la misma para todos los objetos de un objeto del IDD;
  cada tabla guarda su lista, de modo que el `id` de una lista nunca es el de otra. Si eppy amplía el IDD de un objeto
  extensible, la lista es otra y tiene su propia tabla.

**El argumento `idf_writer`** está en las funciones y clases que escriben modelos: `AddAccis`, `run_ep` (los dos
backends), `run_simulation` (y, a través de ella, `run_simulations` y `run_kept_hook_simulation`), `SimulationBase`,
`ParametricSimulation` y `OptimisationSimulation`, `print_available_outputs_mod`, `identify_variable_key_pattern`,
`modify_timesteps_path`, `set_occupancy_to_always_path`, `set_operative_temp_control`, `relative_schedule_files`,
`absolute_schedule_files` y `apply_heating_activation_time_sch`. La GUI escribe con el valor por defecto (su tarea de
las consignas del PMV guarda dentro del contexto), y también las herramientas del repositorio que guardan modelos
(`tools/indoor_adaptation_study.py` y `tools/compare_backends.py`).

**Cómo llega a los procesos que lanza accim.** `check_idf_writer` valida el valor y `active_idf_writer()` da el del
contexto abierto más interior (o el valor por defecto fuera de ellos). Con eso:

- `run_ep` con el backend del EMS: eppy escribe las copias en el proceso principal (`prepare_run`, dentro de
  `runIDFs`), así que basta envolver esa llamada en el contexto.
- `run_ep` con el backend de la API: cada simulación corre en su proceso, que recibe `idf_writer` entre los argumentos
  de `run_simulation`, solo cuando no es el valor por defecto.
- El módulo paramétrico: el objeto guarda `idf_writer` y llama a besos dentro del contexto. El parche de
  `besos.eplus_funcs.run_building` (el que ya escribía todas las cifras de los números) escribe la copia de cada
  simulación en el contexto de `active_idf_writer()`. Los procesos de las simulaciones en paralelo lo reciben en sus
  `worker_kwargs`; los de platypus, como el atributo `_accim_idf_writer` del evaluador (que pone `set_evaluator`); y el
  proceso de una simulación con el gancho del modelo, en el JSON de `run_kept_hook_simulation`. En los tres casos, solo
  cuando no es el valor por defecto: los argumentos de las tareas existentes, y los tests que los comparan, son los de
  antes.

**El resultado.** Con eppy 0.6.7, el archivo escrito con la tabla es idéntico, byte a byte, al que escribe eppy solo
(671 034 bytes el modelo de ejemplo con el ACCIS y las consignas del SET), y tarda 0,4 s en lugar de 34 s. Medido el 9
de diciembre en el servidor, con ese modelo, EnergyPlus 25.1 y salidas horarias:

| | eppy 0.5.69 | eppy 0.6.7 con la tabla | eppy 0.6.7 tal cual (`'eppy'`) |
| :--- | ---: | ---: | ---: |
| `saveas` del modelo | 0,1 s | 0,4 s | 34 s |
| Dos días con el gancho de la tabla del SET (`run_kept_hook_simulation`) | 10,9 s | 10,7 s | 44,4 s |
| Un año con ese gancho | 56,4 s | 60,4 s | 89,0 s |
| Dos días con el gancho del estándar 24 (bisección) | 49,5 s | 49,7 s | 80,0 s |
| Un año con ese gancho | 7 min 32 s | 7 min 26 s | no medido |
| Cada fila de una simulación paramétrica de dos días, `'set setpoints'` | 13,2 s | 14,0 s | 89,8 s |
| Cada fila, estándar 24 con el respaldo del EMS (EnergyPlus solo) | 4,9 s | 5,3 s | 47,4 s |

Es decir: con la tabla, eppy 0.6.7 da los tiempos de eppy 0.5.69, y sin ella cada modelo escrito cuesta 34 s más (dos
veces en cada simulación con gancho del módulo paramétrico, porque el proceso del gancho lo escribe otra vez, más la
copia de seguridad, una vez por estudio). EnergyPlus solo, con el mismo modelo, tarda 2,1 s en los dos días y
33 s en el año. Los tiempos de la sección 84 eran los del contenedor de Linux con eppy 0.6.7 tal cual; la
documentación (`docs/source/parametric_and_optimisation.rst`, «The time of the simulations», y los docstrings de
`accim.sim.energyplus_api.model_hooks` y `accim.parametric_and_optimisation.set_setpoints`) tiene ahora los del
servidor.

**Los tests.** `tests/core/test_idf_writer.py` (16) y
`tests/parametric_and_optimisation/test_parametric_idf_writer.py` (10). Los dos de los archivos corren en procesos
nuevos, con una versión de eppy que escribe las unidades y con otra que no: la del entorno y la de la carpeta de la
variable de entorno `ACCIM_OTHER_EPPY` (hecha con `pip install --target <carpeta> --no-deps eppy==0.6.7`); sin ella se
saltan, como los de las otras versiones de EnergyPlus. Con eppy 0.6.7 se comparan byte a byte el modelo de ejemplo con
el ACCIS y un IDF de salida de `AddAccis`, escritos con la tabla y por eppy solo, y se comprueba que la tabla responde
por todos los campos (a la función de eppy no se le pregunta nada mientras se escribe el modelo) y que da las unidades
de eppy. Con eppy 0.5.69 se comprueba que el contexto no toca nada de `eppy.bunch_subclass` y que los archivos son los
de eppy. El resto comprueba, sin depender de la versión de eppy, la tabla, los contextos anidados y que cada sitio
escribe en el contexto de su `idf_writer` (incluidos los procesos: los argumentos de los workers, el evaluador, el
JSON del proceso del gancho y una simulación real con `run_simulation`).

**Queda pendiente** (`TODO.md`): avisar a eppy del coste de `EpBunch.__repr__` (lo decide el autor). Las opciones de
la implementación que no eligió el autor están en `notes/decisions.md` como provisionales.

## 87. El análisis de sensibilidad con las consignas del SET

Tercera de las ampliaciones del 9 de diciembre (`TODO.md`): comprobar y documentar que el análisis de sensibilidad
del módulo paramétrico (Sobol y Morris, con SALib) funciona con los tipos de parámetros `'set setpoints'` y
`'sun2026 setpoints'`. El análisis ya admitía cualquier parámetro dado como rango, así que no ha hecho falta tocarlo;
faltaban los tests (del análisis de sensibilidad, la suite que recoge pytest solo tenía los dos casos de
`test_sensitivity_analysis_by_epw.py`, con resultados fabricados en el propio test; los guiones
`02_test_parametric_sampling.py` y `05_test_analysis_mixin.py` y los de la carpeta del flujo completo, que sí usan
los muestreos, no se recogen) y saber qué parámetros del SET sirven para él.

**Qué se ha comprobado** (`tests/parametric_and_optimisation/test_set_setpoints_sensitivity.py`, 8 tests):

- **Los planes.** Con `set_midpoint` y `set_band` (sección 85), todas las filas de un plan de `sampling_sobol` o de
  `sampling_morris` se pueden simular: la consigna de calefacción queda siempre por debajo de la de refrigeración. Con
  los rangos de `set_cooling_setpoint` y `set_heating_setpoint`, el plan solo vale si los dos rangos no se solapan; si
  se solapan, `run_parametric_simulation` se para antes de simular nada (`check_plan`).
- **Los índices.** Con un proceso de trabajo que no simula y devuelve salidas que son una función lineal conocida de
  los parámetros, los índices son los exactos: en Morris, el efecto de cada parámetro es su coeficiente por su rango
  (y `sigma` es 0); en Sobol, el reparto de la varianza. Esto comprueba además que los resultados vuelven en el orden
  del plan, que es lo que necesitan los dos métodos (las filas repetidas se simulan una vez y conservan su sitio).
- **Por archivo meteorológico.** `run_sensitivity_analysis_by_epw` da un análisis, una tabla CSV y una figura por EPW.
- **Con EnergyPlus.** Un plan de Morris de seis filas del 15 de julio del modelo de ejemplo en Sevilla, simulado en
  dos procesos con el gancho que guarda cada modelo: la energía de refrigeración baja con el punto medio y con el
  ancho de la banda en todos los pasos del plan. Y otro del estándar 24 con el respaldo del EMS (EnergyPlus solo), con
  `set_offset` y `ems_relaxation`.

**Lo que se ha cambiado en el código** (`accim/parametric_and_optimisation/set_setpoints.py`, `check_parameters`):
`tsv_limit` solo admite tres valores (0,5, 0,7 y 1,0). Dado como rango pasaba `set_parameters`, porque solo se
probaban sus dos extremos, que son válidos, y el estudio se paraba con el `ValueError` del modificador en la primera
simulación cuya muestra cayese entre ellos (comprobado en `ec56925` con un plan de hipercubo latino de cuatro filas:
se paró en la primera). Ahora `set_parameters` lo rechaza con un `ValueError` que dice que se dé como lista de
opciones; como lista no es un parámetro de los planes de Sobol y Morris (que solo admiten rangos), pero sí de
`sampling_full_set` y `sampling_custom`. Con el estándar 24 son rangos `set_offset` (modo de confort 2) y, con el
respaldo del EMS, `ems_relaxation` y `ems_slope`.

**Tres cosas que han salido al probar** y que quedan anotadas, sin cambiar nada (entrada nueva en `TODO.md`, P3, para
que decida el autor):

- `run_sensitivity_analysis` no comprueba que su método sea el del muestreo del plan, y SALib no siempre lo nota:
  probado con SALib 1.5.2, los resultados de un plan de Morris con un número par de trayectorias se analizan como si
  fueran de Sobol, sin error y con índices sin sentido (de primer orden negativos y totales mayores que 1), y los de
  un plan de Sobol como si fueran de Morris. La documentación lo avisa.
- `sampling_morris` no le da semilla a SALib, así que su plan es otro en cada ejecución; el de `sampling_sobol` es
  siempre el mismo, pero usa `SALib.sample.saltelli`, que SALib anuncia que va a quitar.
- Por eso los dos tests con EnergyPlus simulan un plan distinto cada vez. Para que eso no los haga inestables, se han
  simulado una vez los 16 puntos de la rejilla de cada uno (los cuatro niveles de cada rango): lo que comprueban los
  tests se cumple en las 32 trayectorias que SALib puede sortear y en sus 1024 parejas. De paso se ve que, en una
  banda estrecha o alta, la consigna de calefacción del SET es alta: en el modelo de ejemplo (cuyas ventanas se abren
  por encima de 24 °C), las filas con una consigna de calefacción de 23 °C de SET o más necesitaron calefacción el
  15 de julio en Sevilla (116 MJ con consignas de 25 y 27 °C de SET, cuya refrigeración fue de 144 MJ), y las de 21 °C
  o menos, no. La documentación lo avisa: en un estudio así hay que leer juntas la calefacción y la refrigeración.

**La documentación**: un apartado «The sensitivity analysis» en la sección *The setpoints of the SET* de
`docs/source/parametric_and_optimisation.rst`, con un ejemplo, y la sección *Sensitivity analysis* de la misma página.

Las elecciones que no ha hecho el autor (rechazar el rango de `tsv_limit` en lugar de redondear las muestras, no
tocar los muestreos y dejar los tests con los planes que sortea `sampling_morris`) están en `notes/decisions.md` como
provisionales.

## 88. Los ganchos del ATHB y del PMV guardan sus argumentos en el modelo, con sus tipos de parámetros

Cuarta de las ampliaciones del 9 de diciembre (`TODO.md`; la parte 1 de lo que quedaba de la entrada «A4 and A6»).
Desde la sección 84, los modelos preparados para los ganchos del SET y del estándar 24 guardan los argumentos de su
gancho en el programa del EMS `HookArguments` (que nada ejecuta), y el módulo paramétrico los cambia en cada modelo y
simula cada uno con el gancho hecho a partir de ellos. Los otros dos ganchos de accim, el del ATHB
(`apply_athb_setpoints`) y el del PMV de Fanger como consignas de temperatura (`apply_pmv_hook_setpoints`), no
guardaban nada: el gancho solo existía como el objeto de Python que devolvía la función, `hook_from_model` daba `None`
para sus modelos y el módulo paramétrico se paraba con un error si se le daba uno.

**Qué guarda ahora el modelo.** Las mismas líneas `set HookArg_<argumento> = <número>`, con dos tipos de gancho más
(el argumento `kind`): 3, el ATHB; 4, el PMV (1 y 2 son el SET y el estándar 24).

- **ATHB**: las dos consignas del ATHB_PMV; la tasa metabólica y la velocidad del aire, si se dieron como números
  (no si el gancho las lee de los objetos People); el aislamiento de la ropa solo si se dio un número (con
  `clo='adaptive'`, la ropa de la adaptación conductual, no hay línea: es el valor por defecto); y la tolerancia, las
  iteraciones y el rango de la bisección.
- **PMV**: las dos consignas del PMV; la tasa metabólica, la ropa y la velocidad del aire, si se dieron como números;
  la tolerancia, las iteraciones y el rango; el modo de la temperatura radiante media (con su código, como en el SET);
  y `relative_air_speed` como 1 o 0.

**Qué se puede hacer con ello** (`accim/sim/comfort_hooks.py`):

- `hook_from_model(building)` y `hook_from_file(path)` rehacen el gancho del tipo que guarde el modelo, sea cual sea
  de los cuatro (`AthbSetpointHook.from_model` es nuevo; el del PMV usa el `from_model` que hereda del gancho del
  SET, con el que comparte sensores). Con eso `run_kept_hook_simulation` simula también estos modelos, sin tocarlo.
- `modify_athb_setpoints(building, **argumentos)` y `modify_pmv_hook_setpoints(building, **argumentos)` cambian los
  argumentos guardados, como `modify_set_setpoints` con los del SET: las consignas; `met`, `clo` y `air_speed` si el
  modelo guarda números de ellos (la ropa del ATHB, siempre: un número o `'adaptive'`); la tolerancia, las
  iteraciones y el rango; y, con el PMV, `relative_air_speed`. Antes de cambiar nada hacen el gancho con los
  argumentos nuevos para comprobarlos. Cada función cambia solo los modelos de su gancho: si se le da el de otro, el
  error dice qué función usar.

**En el módulo paramétrico**: dos tipos de parámetros nuevos, que funcionan como los del SET (`setpoints_arguments`
con los argumentos de la función que prepara los modelos; `bypass_add_accis=True` para los modelos ya preparados;
cada simulación en su proceso, con el gancho hecho a partir del modelo):

| `parameters_type` | Parámetros propios |
| :--- | :--- |
| `'athb setpoints'` | `athb_cooling_setpoint`, `athb_heating_setpoint`, `athb_met`, `athb_air_speed`, `athb_clo` |
| `'pmv hook setpoints'` | `pmv_hook_cooling_setpoint`, `pmv_hook_heating_setpoint`, `pmv_hook_met`, `pmv_hook_clo`, `pmv_hook_air_speed` |

Los dos tienen además los argumentos del ACCIS que actúan sobre las consignas de un gancho (la tolerancia, el mínimo
y el máximo, el modo mixto y el limitador de la deriva), como los tipos del SET. Los modificadores están en el módulo
nuevo `funcs_for_besos/param_hooks.py`, y `accim.parametric_and_optimisation.parameters` tiene una clase por
parámetro y las funciones `get_available_params_athb_setpoints()` y `get_available_params_pmv_hook_setpoints()`.

Cosas que conviene saber:

- **Los parámetros del PMV del gancho empiezan por `pmv_hook_`** porque `pmv_cooling_setpoint`,
  `pmv_heating_setpoint` y `pmv_setpoint` ya son parámetros de `'apmv setpoints'` y `'epmv setpoints'` (los
  termostatos de Fanger, que son otras consignas), y el módulo busca el modificador de cada parámetro por su nombre.
  Por eso las dos consignas no se llaman como los argumentos de `apply_pmv_hook_setpoints`.
- **Los ocupantes solo son parámetros en los modelos preparados con números.** El gancho del PMV, por defecto, los lee
  de los objetos People: para variar `pmv_hook_met`, `pmv_hook_clo` o `pmv_hook_air_speed` hay que dar números en
  `setpoints_arguments` (por ejemplo `{'met': 1.2, 'clo': 0.6, 'air_speed': 0.1}`); si no, `set_parameters` da un
  `ValueError` que lo dice. Variar los horarios de los objetos People es la ampliación siguiente de `TODO.md`.
- **`athb_clo` solo admite números en un estudio**, porque `set_parameters` convierte a número las opciones de todos
  los parámetros: `'adaptive'` no puede ser una opción de la lista. Para comparar la ropa de la adaptación con una
  fija se simula el modelo preparado con `'adaptive'` en un estudio sin ese parámetro.
- **La consigna de calefacción debe quedar por debajo de la de refrigeración en cada simulación**, como con el SET:
  `sampling_full_set` quita las combinaciones cruzadas, `run_parametric_simulation` se para antes de simular un plan
  que las tenga y `set_parameters` avisa si los valores de las dos se solapan. No hay parámetros de punto medio y
  banda para estas consignas (el autor los pidió para el SET): en los muestreos con rangos, el análisis de
  sensibilidad y las optimizaciones hay que dar rangos que no se solapen, como `(-1.0, -0.2)` y `(0.2, 1.0)`.
- **Un modelo preparado antes de este cambio** con una de las dos funciones no guarda argumentos:
  `hook_from_model` da `None` y el módulo paramétrico lo rechaza con un mensaje que dice que se prepare de nuevo.

**Lo medido** (EnergyPlus 25.1, pythermalcomfort 4.8.1; 15 de julio del modelo de ejemplo de dos zonas en Sevilla,
climatización completa):

- Consigna de refrigeración del ATHB de 0,5 y de 0,2 (1,1 met, 0,1 m/s, ropa de la adaptación): consignas horarias de
  refrigeración de 27,07 a 28,03 °C y de 24,90 a 25,82 °C, y 141,7 y 171,7 MJ de electricidad de refrigeración, sin
  calefacción.
- PMV del gancho (−0,5 y 0,5; 1,2 met; 0,1 m/s) con 0,5 y con 1,0 clo: consignas de refrigeración de 26,42 a 26,98 °C
  y de 23,98 a 24,41 °C, y 150,7 y 214,2 MJ. Con 0,5 clo las consignas de calefacción son de 23,7 a 24,2 °C y el
  modelo gasta además 10,8 MJ en calefacción entre las 03:00 y las 09:00 (con el aire exterior a 19–24 °C), con las
  ventanas abiertas 10 u 11 horas de ese día; con 1,0 clo (consignas de calefacción de 20,3 a 20,7 °C) no hay
  calefacción y las ventanas no se abren. Es lo mismo que pasaba con las consignas altas de calefacción del SET
  (sección 87): en un estudio así hay que leer juntas la calefacción y la refrigeración.
- Ninguna consigna llegó a un extremo del rango de la bisección.
- Tiempo de una simulación con el gancho guardado (un proceso nuevo, salidas horarias; medido con otras ejecuciones
  en marcha en el servidor, así que es aproximado): un año, unos 2 min 35 s con el ATHB y de 3 min 35 s a 3 min 50 s
  con el PMV (leyendo los ocupantes de los objetos People o con números), frente a 33 s con EnergyPlus solo; dos días
  de julio, 19 s y 24–25 s, frente a 2,1 s. Una semana tarda casi lo mismo que dos días (20 s con el ATHB y 26 s
  con el PMV): la mayor parte de esos tiempos cortos no depende de los días simulados.

**Los tests.** `tests/core/test_hook_arguments.py` (24 casos; eran 14): lo que guardan los modelos del ATHB y del
PMV, el gancho rehecho desde el modelo y desde el archivo (leyendo los ocupantes de los objetos People y con
números), los tipos de gancho, los modelos sin el programa, y las dos funciones nuevas (lo que cambian, lo que
rechazan y que entonces no cambian nada). Con EnergyPlus, la simulación de un modelo de cada gancho con el gancho
hecho desde su archivo, en un proceso nuevo, da el mismo archivo ESO, línea a línea, que con el gancho que lo
preparó; y, cambiando en el modelo la consigna de refrigeración de 0,5 a 0,2, el mismo que el modelo preparado
directamente con 0,2. `tests/parametric_and_optimisation/test_hook_setpoints_parameters.py` (nuevo, 12 casos): los
parámetros y sus modificadores, `setpoints_arguments`, los modelos que se aceptan y los que se rechazan,
`set_parameters`, los conjuntos completos y los planes con consignas cruzadas, y una simulación paramétrica de dos
filas de cada tipo con EnergyPlus, en dos procesos: el ESO de cada fila es, línea a línea, el de la simulación de su
`in.idf` con el gancho que hace la función con el valor de la fila.

**Tests cuya especificación cambia con esta tarea** (ninguno se ha saltado ni rebajado; cada uno comprueba el
comportamiento nuevo):

- `test_the_models_of_the_other_hooks_keep_no_arguments` (`tests/core/test_hook_arguments.py`) comprobaba que los
  modelos del ATHB y del PMV no guardaban argumentos. Lo sustituye
  `test_the_models_that_keep_no_arguments_of_their_hook`, que comprueba lo mismo (ningún gancho desde el modelo ni
  desde el archivo, y los errores de `from_model` y de las tres funciones que cambian argumentos) en los modelos sin
  el programa `HookArguments`, es decir, los preparados antes de que accim los guardase.
- Tres aserciones de `tests/parametric_and_optimisation/test_set_setpoints_parameters.py` y una de
  `test_epmv_parameters.py`: la lista de los tipos de parámetros de dos mensajes de error (ahora con los dos nuevos),
  y un modelo del ATHB dado a `'set setpoints'`, que antes se rechazaba «porque no guarda sus argumentos» y ahora se
  rechaza por ser de otro gancho (el primer mensaje se sigue comprobando con ese mismo modelo sin su programa).
- La lista de `tests/parametric_and_optimisation/test_legacy_names.py` de los parámetros posteriores a accim 1.0.0,
  que no tienen nombre de accim 0.x: incluye los diez parámetros nuevos. La primera ejecución de la suite completa
  falló solo en la prueba de esa lista, y la suite se repitió entera con la lista corregida.

**Queda pendiente** (la entrada «A4 and A6» de `TODO.md`): que `run_ep` y la GUI rehagan el gancho de cada modelo, y
el check 4 de `verify_accim_simulation` con los argumentos guardados; es la tarea siguiente. Las elecciones que no ha
hecho el autor (los tipos 3 y 4, una función por gancho, los nombres de los tipos de parámetros y de sus parámetros,
lo que no es parámetro, `athb_clo` solo con números y el módulo nuevo) están en `notes/decisions.md` como
provisionales.

## 89. `run_ep`, la GUI y el check 4 con los ganchos que guardan los modelos

Quinta de las ampliaciones del 9 de diciembre, y la que cierra la entrada «A4 and A6» de `TODO.md` (que desaparece).
Desde la sección 88, los modelos preparados para las consignas de cualquiera de los cuatro ganchos de accim (el ATHB,
el SET, el estándar 24 y el PMV de Fanger como consignas de temperatura) guardan los argumentos de su gancho, y
`hook_from_file` lo rehace. Pero había tres sitios en los que el gancho seguía siendo un objeto de Python que había
que conservar y pasar a mano: `run_ep`, la GUI y el check 4 de `verify_accim_simulation`.

**`run_ep` rehace el gancho de cada modelo** (`accim/run/run.py`, `accim/sim/energyplus_api/runner.py`). Con
`backend='api'` y sin ningún gancho de consignas en `hooks`, cada modelo de la carpeta se simula con el gancho hecho
a partir de los argumentos que guarda, en el proceso de su simulación. Ya no hace falta `hooks=[hook]`, y una carpeta
puede tener modelos de los cuatro ganchos mezclados con modelos sin gancho:

```python
run_ep(backend='api', only_accim_idfs=False, confirm=True)
```

- Si se da un gancho de consignas en `hooks`, se usa para todos los modelos, como antes (los guiones que ya lo hacían
  dan los mismos resultados).
- Los modelos que no guardan argumentos (los preparados antes de que accim los guardase) se simulan como antes: con
  las consignas del estándar de confort de sus zonas y el aviso `MissingHookWarning`. El aviso, y el error del backend
  del EMS, nombran ahora las cuatro funciones (faltaba `apply_pmv_hook_setpoints`) y dicen que se simule con
  `run_ep(backend='api')`.
- Un gancho que no se puede hacer (argumentos guardados que no valen, o falta pythermalcomfort) es el error de su
  simulación, no el de las demás.
- Para quien llame al backend de la API directamente: el argumento nuevo `kept_hook` de `run_simulation` y
  `run_simulations` (`False` por defecto), y las funciones `kept_hooks(idf)` y `keeps_a_hook(idf)`.

**La GUI tiene una pestaña nueva, «3. Setpoints of a hook»** (`accim/gui`). Aplica a un IDF con el ACCIS las
consignas de un gancho (`athb`, `set`, `sun2026` o `pmv`) y lo guarda con otro nombre (por defecto `<IDF>_ATHB.idf`,
`<IDF>_SET.idf`, `<IDF>_Sun2026.idf` o `<IDF>_PMVhook.idf`; nunca sobrescribe el IDF de partida). Los campos son los
argumentos de cada función: los que no son de la función elegida se desactivan; un campo vacío deja el valor por
defecto de la función (una nota los muestra); la palabra `people` en la tasa metabólica, la ropa o la velocidad del
aire hace que el gancho las lea de los objetos People; y hay una casilla para pedir las salidas de esas entradas
(`add_people_input_outputs`), que son las que necesita el check 4. Los modelos se simulan después en la pestaña de las
simulaciones con el backend `api`. Las pestañas siguientes cambian de número (de «4. Rename the EPWs» a «8. Parametric
study»); los archivos de sesión guardados antes se abren igual, porque nombran las pestañas por su clave.

**El check 4 comprueba las zonas con consignas de un gancho**, que antes dejaba sin comprobar («not checked»)
(`accim/utils/verification.py`). Rehace el gancho que guarda el modelo y lo ejecuta de nuevo en cada paso de tiempo
del periodo de simulación, dándole los valores que leyeron sus sensores, tomados de las salidas con frecuencia de paso
de tiempo. Con eso comprueba:

- las consignas de la zona, como las de las demás zonas (`Check4_ACST`, `Check4_AHST`...), con la tolerancia y el
  mínimo y el máximo de las consignas: `compute_setpoints` tiene el argumento nuevo `hook_setpoints`, con el que da
  las consignas del gancho al ACCIS igual que el programa `ApplyHookSetpoints_<zona>`;
- las demás salidas del gancho: la ropa y la tasa metabólica adaptadas del ATHB (`Check4_ATHB_clo`,
  `Check4_ATHB_met`), `Check4_ATHB_PMV`, `Check4_SET`, `Check4_TSV_causal`, `Check4_HoursInCausalBand`,
  `Check4_HookPMV` y las horas con una consigna en un límite de su rango;
- que el gancho se ejecutó: una zona preparada para un gancho y simulada sin él es una discrepancia nueva,
  `Check4_hook`, y sus consignas se comprueban entonces como las del estándar de confort de la zona.

El resumen dice por qué no se comprueba una zona (solo hay salidas horarias, el modelo no guarda argumentos, el gancho
no se puede hacer —por ejemplo, sin pythermalcomfort—, falta una salida, la zona tiene el limitador de la deriva, o
tiene el respaldo del EMS y se simuló sin gancho) y cuántos pasos de tiempo se quedan sin comprobar.

**Una salida nueva en los modelos: `HookRH_<zona>`.** Es lo único que se ha tenido que añadir a los modelos, y es
la razón de que el check 4 salga exacto. Todos los valores que lee un gancho se pueden tomar de las salidas (de la
fila del paso o de la anterior) menos la humedad relativa: el sensor lee la del último paso del sistema, y la salida
de la zona es la media del paso de tiempo (es lo que ya recogía la entrada de `TODO.md` del 19 de noviembre). En dos
días de julio del modelo de ejemplo, las dos difieren en más de 0,5 puntos en 50 a 74 de los 287 pasos de cada zona
(hasta 8,3 puntos), y las consignas del ATHB calculadas con la salida de la zona se apartan de las de la simulación
hasta 0,156 K: ninguna tolerancia distinguiría eso de una consigna mal calculada. Por eso el gancho anota en cada
paso la humedad que ha leído, en una variable global del EMS que el modelo saca como salida (vale 0 si el gancho no
tenía los valores de sus sensores, y en las simulaciones sin gancho, que es como el check 4 sabe que no se ejecutó).
Los demás resultados de los modelos no cambian, dígito a dígito. Los modelos preparados antes de este cambio se
simulan igual, pero el check 4 avisa de que no puede comprobar sus zonas sin esa salida.

**Medido con EnergyPlus 25.1** (15 y 16 de julio del modelo de ejemplo en Sevilla, 288 pasos de tiempo por zona): el
check 4 no da ninguna discrepancia a 0,001 K con el ATHB (con números y con las entradas de los objetos People), el
SET (por su tabla, con mínimo y máximo de las consignas, y por bisección), el estándar 24 (con y sin el respaldo del
EMS) y el PMV. Tarda lo que el gancho en la simulación: de 2 a 5 ms por zona y paso de tiempo, es decir, de 2 a 4,5
minutos por zona en un año con seis pasos por hora.

**La documentación** (`docs/source/4_detailed use.md`): `compute_setpoints(hook_setpoints=...)` en la sección 4.3.1,
el check 4 con los ganchos en la 4.6.1, `run_ep` con el gancho de cada modelo en la 4.9 y en los ejemplos de las
secciones 4.9.1 a 4.9.4 (ya sin `hooks=[hook]`), y las ocho pestañas de la GUI en la 4.10.

**Tests** (ninguno saltado ni rebajado): los nuevos `tests/core/test_run_ep_kept_hooks.py` (6 casos) y
`tests/core/test_verify_hook_setpoints.py` (12, con una simulación de dos días por cada gancho y variante), 19 casos
nuevos en `tests/core/test_gui.py` y 4 en `tests/core/test_preview.py`. Han cambiado de especificación con esta tarea:

- `tests/core/test_gui.py`: la lista de las pestañas (ocho) y dos mensajes de una sesión, con los números nuevos de
  dos pestañas.
- `tests/core/test_verification.py`: la línea del resumen de las zonas con gancho cuando solo hay salidas horarias,
  que ahora termina con ese motivo.
- `tests/core/test_comfort_hooks.py`, cuatro tests: el del gancho del ATHB comprueba además la humedad que anota (y
  que sin los valores de sus sensores anota un 0, cuando antes no escribía nada); el de `apply_set_setpoints` cuenta
  una salida más por zona; y los dos que dan las consignas del SET al modelo del ATHB de los otros tests (quitándole a
  mano los sensores, porque accim rechaza un modelo que ya tiene los de otro gancho) le quitan también la variable y
  las salidas de la humedad, que la función del SET vuelve a añadir.

**Queda pendiente** (`TODO.md`, la entrada de las ampliaciones): los horarios de los objetos People como parámetros;
el respaldo del EMS de `apply_set_setpoints`; el estándar 24 en `AddAccis`; el gancho más rápido del estándar 24; los
objetivos y restricciones; la pestaña paramétrica de la GUI; y el cuaderno. Las elecciones que no ha hecho el autor
(que `run_ep` rehaga los ganchos solo cuando no se le da ninguno, la salida `HookRH_<zona>`, que el check 4 ejecute
el propio gancho y solo con salidas de paso de tiempo, `Check4_hook`, la pestaña en tercer lugar y los nombres de los
IDF que escribe) están en `notes/decisions.md` como provisionales.

## 90. Los horarios de los objetos People como parámetros de las consignas de los ganchos

Sexta de las ampliaciones del 9 de diciembre. Los ganchos de accim leen de los objetos People las entradas de los
ocupantes de las que no se les da un número (`met`, `clo` o `air_speed` a `None`): el del estándar 24 siempre, el
del PMV por defecto, y los del SET y del ATHB cuando se les pide. Esos modelos no tenían ningún parámetro de sus
ocupantes en el módulo paramétrico: `set_met`, `pmv_hook_clo` y similares son los de los modelos preparados con
números, y `clothing_insulation`, `activity_level` y `air_velocity` solo existían en `'apmv setpoints'` y
`'epmv setpoints'`.

**Los parámetros** (`accim/parametric_and_optimisation/params_dicts.py`, `people_inputs_params`). Los cuatro tipos
de parámetros de los ganchos (`'set setpoints'`, `'sun2026 setpoints'`, `'athb setpoints'` y
`'pmv hook setpoints'`) tienen ahora los tres parámetros de todo el año y seis nuevos, uno por entrada y temporada:

| Entrada del gancho | Todo el año | Una temporada |
|---|---|---|
| Tasa metabólica (`met`) | `activity_level` (W/persona) | `activity_level_heating_season`, `activity_level_cooling_season` |
| Ropa (`clo`) | `clothing_insulation` (clo) | `clothing_insulation_heating_season`, `clothing_insulation_cooling_season` |
| Velocidad del aire (`air_speed`) | `air_velocity` (m/s) | `air_velocity_heating_season`, `air_velocity_cooling_season` |

`'athb setpoints'` no tiene los de la ropa, porque su gancho nunca la lee de los objetos People. Cada parámetro
nuevo tiene su clase en `parameters.py` (`CloHeatingSeason`, `CloCoolingSeason`, `MetHeatingSeason`,
`MetCoolingSeason`, `AirVelocityHeatingSeason` y `AirVelocityCoolingSeason`).

```python
from accim.sim.apmv import set_pmv_input_parameters

# La ropa de las dos temporadas, en los horarios que leen los parámetros de una temporada
set_pmv_input_parameters(building, clothing_insulation={'heating_season': 1.0, 'cooling_season': 0.5})
sim = ParametricSimulation(buildings=[building], epws=['Seville.epw'], parameters_type='pmv hook setpoints',
                           output_frequencies=['hourly'], script_type='vrf_ac')
sim.set_parameters(accis_params_dict={'clothing_insulation_cooling_season': [0.4, 0.5, 0.6],
                                      'clothing_insulation_heating_season': [0.9, 1.0, 1.1],
                                      'air_velocity': [0.1, 0.3]})
```

Las reglas, que `set_parameters` comprueba al definir los parámetros (probándolos en una copia de cada modelo) y no
en la primera simulación:

- Los parámetros de una temporada usan la temporada de refrigeración del ACCIS de cada zona (por defecto, del 1 de
  mayo al 30 de septiembre) y conservan el valor de la otra temporada, que leen del horario de cada objeto People.
  Ese horario tiene que tener un único valor para todo el año, o ser uno de los que escribe
  `set_pmv_input_parameters` con un valor por temporada y esos mismos días. Con cualquier otro (por ejemplo, el de la
  ropa del modelo de ejemplo de dos zonas, que cambia el 2 de abril y el 1 de octubre) da un error que dice qué
  hacer: fijar las dos temporadas en el modelo antes del estudio, como en el ejemplo.
- Un estudio lleva el parámetro de todo el año de una entrada o los de sus temporadas, no ambos (el resultado
  dependería del orden de los parámetros).
- Un modelo solo admite el parámetro de una entrada si su gancho la lee de los objetos People. Si guarda un número,
  el error nombra el parámetro de ese número (`set_met`, `athb_air_speed`, `pmv_hook_clo`...).
- No se admiten los modelos con varios objetos People en una zona del gancho (cada objeto recibe su propio horario, y
  el gancho lee uno por zona).
- La actividad es también el calor que desprenden los ocupantes: sus parámetros cambian las ganancias internas además
  de las consignas.

**Por qué no bastaba con añadir los parámetros a esos tipos** (`accim/sim/comfort_hooks.py`). Los sensores de un
gancho son los de los horarios que tenían los objetos People cuando se preparó el modelo, y
`set_pmv_input_parameters` les da horarios nuevos (`Sch_Clo_<people>`...), que esos sensores no leen: las consignas
no habrían seguido al parámetro. Hay dos funciones nuevas, que también sirven fuera del módulo paramétrico:

- `kept_people_inputs(building)` dice qué entradas lee de los objetos People el gancho de un modelo (`'met'`,
  `'clo'`, `'air_speed'`; `None` si el modelo no guarda argumentos de un gancho).
- `update_people_sensors(building)` vuelve a añadir los sensores del gancho para los objetos People tal como están
  ahora. Hay que llamarla después de cambiar los horarios de los objetos People (o su método de cálculo de la ropa)
  en un modelo ya preparado para un gancho; los parámetros lo hacen solos en cada simulación.

**`set_pmv_input_parameters`** (`accim/sim/apmv.py`) admite ahora la velocidad del aire por temporada y un
diccionario con una sola temporada (`{'cooling_season': 0.6}`, que antes era un error), que conserva el valor de la
otra. Además se ha corregido un fallo: ponía el modelo de Fanger en el primer campo de modelos de confort de los
objetos People, y en los modelos con el ACCIS ese campo tiene `AdaptiveASH55`, cuya media móvil lee un sensor del
ACCIS, así que EnergyPlus se paraba con un error fatal. Ahora lo pone en el primer campo vacío, junto a los demás.

**Medido** el 15 de julio del modelo de ejemplo de dos zonas en Sevilla (EnergyPlus 25.1, salidas horarias):

- Consignas del PMV del gancho (−0,5 y 0,5), con el parámetro `activity_level_cooling_season`: con 110,7 W/persona
  (la actividad del modelo, 1,06 met), consignas de refrigeración de 27,1 a 27,7 °C y 140,9 MJ de electricidad de
  refrigeración; con 140 W/persona (1,34 met), de 26,1 a 27,0 °C y 154,0 MJ (un 9 % más). La fila con la actividad
  del modelo da, dígito a dígito, los resultados del modelo sin el parámetro.
- Un modelo al que se le cambia la ropa a 0,7 clo después de aplicar las consignas, con `update_people_sensors`, da
  dígito a dígito los resultados del modelo preparado con 0,7 clo antes de aplicarlas: consignas de refrigeración de
  26,0 a 26,6 °C, entre 0,9 y 1,2 K por debajo de las del modelo (0,5 clo) en todas las horas. Con el respaldo del
  EMS del estándar 24 y EnergyPlus solo, lo mismo (de 26,4 a 27,5 °C frente a 27,8 a 29,0 °C).

**La documentación**: la subsección nueva *The occupants of the People objects as parameters* de
`docs/source/parametric_and_optimisation.rst` (con la tabla de los parámetros, un ejemplo y las reglas), y las
secciones 4.8 y 4.9.2 de `docs/source/4_detailed use.md`.

**Tests** (ninguno saltado ni rebajado): los nuevos `tests/core/test_update_people_sensors.py` (17 casos, dos con
EnergyPlus) y `tests/parametric_and_optimisation/test_people_inputs_parameters.py` (10, uno con una simulación
paramétrica), y 10 casos nuevos en `tests/core/test_pmv_input_parameters.py`. Han cambiado de especificación con
esta tarea:

- `tests/core/test_pmv_input_parameters.py`: el caso del diccionario con una sola temporada, que antes se rechazaba
  por sus claves y ahora solo porque el horario de la ropa del modelo de ejemplo no se puede leer.
- `tests/parametric_and_optimisation/test_set_setpoints_parameters.py` y `test_hook_setpoints_parameters.py`: las
  listas de los parámetros de los cuatro tipos, que tienen los nuevos entre los del gancho y los del ACCIS.
- `tests/parametric_and_optimisation/test_legacy_names.py`: los seis nombres nuevos, entre los que no tienen nombre
  de accim 0.x.
- `tests/core/test_energyplus_versions.py` (`test_people_instances_simulate_as_people_with_apmv_setpoints_and_26_2`):
  esperaba en los objetos People:Definition del modelo de ejemplo los modelos de confort que dejaba
  `set_pmv_input_parameters` antes de la corrección (`Fanger`, `AdaptiveCEN15251` y `Fanger`: Fanger escrito sobre
  `AdaptiveASH55`), y ahora espera los que tenían (`AdaptiveASH55`, `AdaptiveCEN15251` y `Fanger`); el resto del
  test no cambia. Lo encontró la primera pasada de la suite completa, que se repitió entera después.

**Queda pendiente** (`TODO.md`, la entrada de las ampliaciones): el respaldo del EMS de `apply_set_setpoints`; el
estándar 24 en `AddAccis`; el gancho más rápido del estándar 24; los objetivos y restricciones; la pestaña
paramétrica de la GUI; y el cuaderno. Las elecciones que no ha hecho el autor (los nombres de los parámetros de una
temporada, que la temporada sea la del ACCIS, que solo los tengan los tipos de los ganchos, que se rechace el horario
que no se puede leer en vez de suponer un valor, y las tres cosas que rechaza `set_parameters`) están en
`notes/decisions.md` como provisionales, y hay dos entradas nuevas en `TODO.md` con las preguntas que dejan abiertas.

## 91. El respaldo del EMS para las consignas del SET de `apply_set_setpoints`

Séptima de las ampliaciones del 9 de diciembre. El estándar 24 tenía desde el 18 de noviembre un respaldo en el EMS
(`apply_sun2026_setpoints(ems_fallback=True)`): un programa que ajusta las consignas de cada zona a partir del SET del
modelo de Pierce que calcula EnergyPlus, con el que sus modelos se simulan con EnergyPlus solo. Las consignas del SET
de `apply_set_setpoints` no lo tenían: sus modelos necesitaban siempre el gancho y la API de Python de EnergyPlus, es
decir, un proceso nuevo por simulación en el módulo paramétrico, unos 13 s por día del modelo de ejemplo con la
bisección, y ninguna forma de simularlos con las versiones de EnergyPlus anteriores a la 24.2.

**Qué hace** (`accim/sim/comfort_hooks.py`, `accim/sim/ems/set_feedback.py`).

```python
from accim.sim import comfort_hooks as ch

ch.apply_set_setpoints(building, set_cooling_setpoint=27, set_heating_setpoint=21,
                       method='bisection', tr_mode='zone', ems_fallback=True)
# ems_relaxation=0.5 y ems_slope=1.0 por defecto, como en el estándar 24
```

Con `ems_fallback=True`, cada zona recibe el programa `SetSETFeedback_<zona>` del estándar 24, sin sus líneas del TSV
causal. En cada paso de tiempo lee el SET de Pierce de EnergyPlus del paso anterior y la temperatura operativa de la
zona, estima cada consigna como la temperatura operativa cuyo SET sería la consigna del SET si el SET creciera
`ems_slope` K por cada K de temperatura operativa, y mueve la consigna una fracción `ems_relaxation` del camino hasta
esa estimación. Los objetos People reciben el modelo de Pierce y la salida de su SET. El modelo guarda `ems_fallback`,
`ems_relaxation` y `ems_slope` junto a los argumentos de su gancho; `modify_set_setpoints` cambia los dos últimos,
rechaza `air_speed_heating` en estos modelos y reescribe los programas con las consignas del SET que guarda el modelo
(también con `set_midpoint` y `set_band`).

- Con EnergyPlus solo (`run_ep(backend='ems')`, EP-Launch, las versiones anteriores a la 24.2), las consignas son las
  del respaldo. Tres días del modelo de ejemplo tardan 3 s, frente a 40 s con el gancho por bisección.
- Con la API y el gancho que guarda el modelo (`run_ep(backend='api')`), manda el gancho, y los resultados son, dígito
  a dígito, los del modelo sin el respaldo.
- accim sin pythermalcomfort prepara y modifica estos modelos: el gancho por bisección no calcula ningún SET hasta que
  se ejecuta.

**Qué necesita, y por qué es un error y no un cambio silencioso.** El SET de EnergyPlus usa la tasa metabólica, la
ropa y la velocidad del aire de los horarios de los objetos People, y la temperatura radiante media de cada zona. Un
respaldo basado en él solo puede seguir al gancho que lee lo mismo: `method='bisection'`, `tr_mode='zone'`, y `met`,
`clo`, `air_speed` y `air_speed_heating` a `None`. Con cualquier otra combinación (los valores por defecto de la
función son `method='table'` y `tr_mode='equal_air'`), la función da un `ValueError` que nombra los argumentos que no
valen, antes de tocar el modelo. La alternativa, cambiar esos argumentos en silencio, habría dado un modelo distinto
del pedido.

**Cuánto se parece al gancho.** Medido el 10 de diciembre con el modelo de ejemplo de dos zonas en Sevilla (aire
acondicionado completo, EnergyPlus 25.1, consignas del SET de 21 y 27 °C; 1,06 met, 0,5 clo en verano y 1,0 clo en
invierno). Las cifras son las del respaldo respecto del gancho, con las consignas sin la tolerancia, en las dos zonas:

| Medición | Consigna de refrigeración mientras la zona se enfría (media) | Electricidad de refrigeración |
|---|---|---|
| 15 a 17 de julio | 0,12 K por debajo | +1,0 % (486,7 frente a 481,8 MJ) |
| Semana del 15 al 21 de julio | 0,15 y 0,17 K por debajo | +2,7 % (1012,7 frente a 986,4 MJ) |
| La misma semana, con las ventanas cerradas | 0,10 y 0,12 K por debajo | +0,7 % (1241,4 frente a 1233,2 MJ) |
| Semana del 8 al 14 de enero, con las ventanas cerradas | 0,18 y 0,17 K por debajo | +4,9 % (530,7 frente a 505,8 MJ) |
| La misma, con `ems_slope=0.78` | 0,12 y 0,11 K por debajo | +4,2 % (526,8 frente a 505,8 MJ) |
| Semana del 8 al 14 de enero, con las ventanas del modelo | 0,35 y 0,29 K por debajo | +74,5 % (423,3 frente a 242,5 MJ) |
| La misma, con `ems_slope=0.78` | 0,18 y 0,20 K por debajo | +28,1 % (310,7 frente a 242,5 MJ) |

Lo que dicen esas cifras:

- Mientras una zona se enfría, la consigna del respaldo queda entre 0,10 y 0,35 K por debajo de la del gancho. La
  mayor parte es la diferencia entre los dos SET: en esos pasos de tiempo, el de EnergyPlus queda entre 0,12 y 0,19 K
  por encima del de pythermalcomfort.
- La consigna que está lejos de la zona es una extrapolación con la pendiente. 1,0 K de SET por K encaja con los 0,5
  clo del verano, y alrededor de 0,8 con los 1,0 clo del invierno: con la pendiente por defecto, en enero la consigna
  de refrigeración queda 0,6 K por debajo de la del gancho de media y la de calefacción 1,0 K por encima. `ems_slope`
  es un único número para toda la simulación.
- Donde otro control conmuta cerca de una consigna, los resultados son sensibles a esas décimas. Las ventanas del
  modelo de ejemplo tienen un control propio que las abre por encima de 24 °C de temperatura del aire, en torno a las
  consignas de refrigeración del invierno, y las dos simulaciones las abren en pasos de tiempo distintos (en la semana
  de enero, 131 con el gancho, 56 con el respaldo y 94 con `ems_slope=0.78`). De ahí las diferencias grandes de esa
  semana; con las ventanas cerradas todo el tiempo, la diferencia baja al 4,9 %.
- Con 1,2 met (126 W/persona), las consignas de refrigeración del respaldo quedan 0,9 K por debajo de las del gancho,
  y la electricidad de refrigeración un 12,2 % por encima. Es el límite ya conocido del SET de EnergyPlus, que solo
  coincide con el de pythermalcomfort hasta alrededor de 1,05 met.

El gancho sigue siendo la referencia; el respaldo es una aproximación suya que EnergyPlus ejecuta solo.

**El módulo paramétrico** (`accim/parametric_and_optimisation`). `setpoints_arguments` admite `ems_fallback`,
`ems_relaxation` y `ems_slope` con `'set setpoints'`, y besos simula esos modelos con EnergyPlus solo, sin un proceso
nuevo por simulación. `'set setpoints'` tiene dos parámetros más, `ems_relaxation` y `ems_slope` (37 en total), que
solo admiten los modelos con el respaldo. Esos modelos, a cambio, no admiten `set_met`, `set_clo`, `set_air_speed` ni
`set_air_speed_heating`: sus ocupantes son los de los objetos People, con los parámetros de la sección 90.

```python
parametric = ParametricSimulation(
    buildings=[building], epws=['Seville.epw'], parameters_type='set setpoints',
    output_frequencies=['hourly'], script_type='vrf_ac',
    setpoints_arguments={'set_cooling_setpoint': 27, 'set_heating_setpoint': 21,
                         'method': 'bisection', 'tr_mode': 'zone', 'ems_fallback': True},
)
parametric.set_parameters(accis_params_dict={'set_midpoint': (23.0, 25.0), 'set_band': (4.0, 8.0)})
```

Ningún gancho comprueba las consignas de un modelo que EnergyPlus simula solo, así que accim lo hace antes de cada
simulación: lee del fichero las consignas del SET que guarda el modelo y da el `ValueError` del gancho si la de
calefacción no es menor que la de refrigeración (`patches._check_feedback_setpoints`). Hace falta en las
optimizaciones, cuyos valores no se conocen de antemano.

**La interfaz gráfica** (`accim/gui`). En la pestaña «3. Setpoints of a hook», la casilla del respaldo y los campos de
su relajación y de su pendiente valen también con las consignas `set`. La nota de la pestaña dice qué necesita el
respaldo del SET; el formulario no lo comprueba, y se muestra el error de la función.

**Otros cambios pequeños.** Los mensajes que hablaban del respaldo como algo exclusivo del estándar 24 nombran ahora
las dos funciones (el error de `run_ep(backend='ems')`, el `MissingHookWarning` y los errores del módulo paramétrico).
La comprobación 4 de `verify_accim_simulation` no comprueba las zonas simuladas con el respaldo, igual que con el
estándar 24. Y se ha corregido una frase de la docstring de `run_ep`, que decía que los dos backends simulan estos
modelos con las consignas del respaldo: con la API se usan las del gancho que guarda el modelo.

**La documentación**: la parte nueva *The fallback of the EMS: `ems_fallback=True`* de la sección 4.9.2 de
`docs/source/4_detailed use.md` (qué necesita, las mediciones y sus límites), las menciones del respaldo en las
secciones 4.6.1, 4.9.1, 4.9.3 y 4.10, y un ejemplo nuevo con `'set setpoints'` y el respaldo en
`docs/source/parametric_and_optimisation.rst`.

**Tests** (ninguno saltado ni rebajado): los nuevos `tests/core/test_set_fallback.py` (9 casos, tres con EnergyPlus:
los tres días de julio y de enero frente al gancho, y el modelo de ejemplo de EnergyPlus 9.6) y
`tests/parametric_and_optimisation/test_set_fallback_parameters.py` (6, uno con una simulación paramétrica), un caso
nuevo en `tests/core/test_gui.py` y dos modelos nuevos en `tests/core/test_verify_hook_setpoints.py`. Han cambiado de
especificación con esta tarea:

- `tests/core/test_hook_arguments.py`: `ems_slope` en un modelo de `apply_set_setpoints` sin el respaldo daba «cannot
  change ems_slope» y ahora da el error del modelo sin el respaldo (y hay un caso nuevo: `ems_fallback` no se puede
  cambiar).
- `tests/parametric_and_optimisation/test_set_setpoints_parameters.py`: la lista de los parámetros de `'set
  setpoints'`, con los dos nuevos (la usa también `test_people_inputs_parameters.py`, que no cambia), y
  `ems_fallback`, que era el ejemplo de argumento que `apply_set_setpoints` no tenía (ahora lo es `comfort_mode`).
- `tests/parametric_and_optimisation/test_hook_setpoints_parameters.py`: el mensaje para los modelos de una versión de
  EnergyPlus anterior a la 24.2.
- `tests/core/test_gui.py`: `ems_fallback` era un campo que el formulario descartaba con las consignas `set` (ahora lo
  es `tsv_limit`), y el modelo del SET con el respaldo está entre los que simula `run_ep` en el test de la carpeta.
- `tests/core/test_verify_hook_setpoints.py`: la comprobación 4 sin el gancho incluye el modelo del SET con el
  respaldo (el módulo simula doce modelos en vez de diez).

**Queda pendiente** (`TODO.md`): el estándar 24 en `AddAccis`; el gancho más rápido del estándar 24; los objetivos y
restricciones; la pestaña paramétrica de la GUI; y el cuaderno. Las elecciones que no ha hecho el autor (que el
respaldo exija, con un error, el gancho que lee lo mismo que EnergyPlus; los valores por defecto 0,5 y 1,0 y una sola
pendiente para toda la simulación; que el modelo no tenga las salidas del TSV causal; que accim compruebe las
consignas en el módulo paramétrico; y que la GUI no compruebe lo que necesita el respaldo) están en
`notes/decisions.md` como provisionales, y hay una entrada nueva en `TODO.md` que pregunta por la pendiente.

## 92. El estándar de confort 24 (INT Sun2026 SET) en `AddAccis`

Octava de las ampliaciones del 9 de diciembre, y la entrada «`AddAccis` with comfort standard 24 and the fallback of
the EMS» de `TODO.md`, que se cierra. Hasta ahora, el estándar 24 (la banda causal del SET de Sun, Brager y Schiavon,
2026) no tenía código EMS y `AddAccis` daba un `ValueError` con él. Sus modelos se hacían en dos pasos: el IDF de
salida de otro estándar y, después, `apply_sun2026_setpoints`. El resultado llevaba el nombre de ese otro estándar en
el fichero, y su temperatura de confort y sus límites de aplicabilidad en los resultados.

**Qué hace** (`accim/sim/accis.py`, `accim/sim/generation.py`).

```python
from accim.run import run_ep
from accim.sim import accis

accis.AddAccis(
    script_type='vrf_ac', supply_air_temp_input_method='temperature difference', keep_existing_outputs=False,
    output_type='standard', output_frequencies=['hourly'], setpoint_type='temperature',
    comfort_standard=[1, 24], category=[1, 80], comfort_mode=[1, 2],
    set_offset=2.5,                      # modo de confort 2 del 24: el SET neutro (23,6 °C) ∓ 2,5 K
    heating_setpoint_minimum=18.0,
    confirm=True)
# 4 IDF de salida: INT EN16798 (CA_1, CM_1 y CM_2) e INT Sun2026 SET (CA_80, CM_1 y CM_2)
run_ep(backend='api', only_accim_idfs=True, confirm=True, energyplus_version='auto')   # el 24, con su gancho
```

Cada IDF de salida del estándar 24 es el modelo con el ACCIS preparado por `apply_sun2026_setpoints(...,
ems_fallback=True)`: el mismo código del gancho y del respaldo que en los dos pasos, en uno solo. Lleva `CS_INT
Sun2026 SET` en el nombre y guarda los argumentos de su gancho, de modo que:

- con `run_ep(backend='api')` se simula con el gancho, que invierte el SET de pythermalcomfort en cada paso de tiempo;
- con EnergyPlus solo (el backend por defecto de `run_ep`, EP-Launch), las consignas son las del respaldo del EMS, que
  sigue a las del gancho a partir del SET de Pierce de EnergyPlus.

**Los argumentos nuevos.** Son cuatro, con un valor cada uno para todos los IDF de salida del estándar 24, y `None`
por defecto:

| Argumento | Qué es | Con `None` |
|---|---|---|
| `tsv_limit` | Semiancho de la banda de TSV | 0,5, la del artículo (0,7 y 1,0 son extrapolaciones, con aviso) |
| `set_offset` | Modo de confort 2: separación de las consignas respecto del SET neutro de 23,6 °C (K de SET) | El modo 2 no da ningún IDF de salida, con un aviso |
| `ems_relaxation` | Fracción del camino hasta su estimación que recorre cada consigna del respaldo en cada paso de tiempo | 0,5 |
| `ems_slope` | Crecimiento del SET por K de temperatura operativa con el que el respaldo estima las consignas (K/K) | 1,0 |

Las categorías son 80 y 90 (las dos dan la banda del artículo, ±0,5) y los modos de confort, 1 (`'SET band'`) y 2
(`'SET neutral +/- offset'`), solo con `setpoint_type='temperature'`. Los cuatro argumentos no van en el nombre de los
ficheros (para distinguir los de dos llamadas está `name_suffix`), y las preguntas de `AddAccis` no los piden, así que
tampoco ofrecen el estándar 24. Se comprueban antes de leer ningún modelo, y cada IDF de entrada se comprueba antes de
escribir ninguno de salida: el gancho y el modelo de Pierce necesitan los horarios de los objetos People, y el error
nombra el IDF de entrada. Los argumentos que se dan sin que ningún IDF de salida los use producen un aviso.

**Qué tienen sus zonas.**

- *Las consignas del gancho o las del respaldo.* El código EMS del estándar 24 (el subprograma `SetAST_CS24_0`, que
  solo tienen los modelos preparados para él) pone las de los pasos de tiempo en los que ninguno de los dos las da: el
  primero de cada entorno con EnergyPlus solo, y los que tienen un nivel de actividad 0. Son las consignas estáticas
  de la zona, `static_heating_setpoint` y `static_cooling_setpoint` (20 y 28 °C por defecto, las mismas entradas
  `StaticAHST` y `StaticACST` de JPN Aqilah 2025).
- *Ni temperatura de confort ni límites de aplicabilidad*, porque el modelo no los da. `Comfort Temperature_<zona>`
  vale 0 y los límites valen 50, que es lo que ya recibía cualquier estándar sin rama propia en esos programas. En
  consecuencia, los contadores con aplicabilidad cuentan todas las horas como `Discomfortable Non Applicable Cold
  Hours_<zona>`. Las horas dentro de las consignas son las de los contadores sin aplicabilidad (`Comfortable Hours_No
  Applicability_<zona>`, `Occupied Comfortable Hours_No Applicability_<zona>`) y las de `HoursInCausalBand_<zona>`.
- *El estándar 24 en todas las zonas*, con una categoría y un modo de confort, porque el gancho pone las consignas de
  todas las zonas del modelo con una sola banda. `zone_arguments` no puede darles otro estándar, categoría o modo, ni
  dar el 24 a las zonas de los demás IDF de salida (un `ValueError` antes de escribir nada). El resto de los
  argumentos por zona sí vale.

Los IDF de salida de los demás estándares no cambian: son, byte a byte, los de una llamada sin el 24, y los 31
ficheros anteriores del *golden master* siguen iguales.

**Dónde no se comporta como los demás estándares, y cómo lo dice.**

- `modify_accis` no da el estándar 24 a una zona, porque le faltarían los objetos del gancho, ni cambia la categoría o
  el modo de confort de las zonas que lo tienen: son los del gancho, y los cambia `modify_set_setpoints`, que ahora
  los escribe también en las entradas `CAT` y `ComfMod` de las zonas. El resto de los argumentos de esas zonas se
  cambia como en cualquier otra, y una zona puede dejar el estándar 24 (queda como un modelo de los dos pasos).
- En el módulo paramétrico, los parámetros `comfort_standard`, `category` y `comfort_mode` dan un `ValueError` en los
  mismos casos. Antes, el parámetro del estándar ponía el 24 en un modelo sin su código EMS y EnergyPlus se paraba en
  el primer paso de tiempo.
- `get_setpoint_ems_code`, `print_setpoint_ems_code` y `get_setpoint_ems_programs` dan el código del estándar 24, con
  una cabecera que explica qué es. `compute_setpoints` lo admite solo con las consignas del gancho (`hook_setpoints`),
  porque sin ellas daría las estáticas como si fueran las del modelo.
- El mensaje de `hook_comfort_standard_error(24)` ya no dice que el estándar «no tiene código EMS», sino que necesita
  los objetos del gancho y del respaldo, y cómo conseguirlos.

**La interfaz gráfica** (`accim/gui`). El estándar 24 está en la lista de estándares de la pestaña de `AddAccis`, con
cuatro campos para sus argumentos que se activan con él. No está en la tabla de las zonas.

**Cuánto se parece al modelo de los dos pasos, y el respaldo al gancho.** Medido el 10 de diciembre con el modelo de
ejemplo en Sevilla (EnergyPlus 25.1, del 15 al 17 de julio, 6 pasos de tiempo por hora; categoría 80 y modo 1, con los
valores por defecto):

- El IDF de salida es, objeto a objeto, el modelo de los dos pasos sobre JPN Aqilah 2025 en modo 0 (cuyas consignas
  son las mismas estáticas), salvo los programas EMS del estándar.
- Sus resultados coinciden dígito a dígito con los dos backends, salvo 17 de las 118 columnas: la temperatura de
  confort, los límites de aplicabilidad y las horas con aplicabilidad. Lo mismo ocurre en modo mixto, con EnergyPlus
  solo, en tres días de mayo en los que las ventanas se abren.
- Una simulación de esos tres días de julio tarda 2 s con EnergyPlus solo y 50 s con el gancho.
- A partir del segundo día, las consignas de refrigeración del respaldo quedan 0,20 y 0,22 K por encima de las del
  gancho de media (0,38 K en valor absoluto, 1,4 K como máximo), y las de calefacción, 0,06 y 0,08 K por encima (0,12
  y 0,21 K en valor absoluto).
- La comprobación 4 de `verify_accim_simulation`, sobre el IDF simulado con su gancho, no encuentra ninguna
  discrepancia en los 432 pasos de tiempo. Necesita las salidas que leen los sensores del gancho, que `AddAccis` no
  pide: las añade `add_people_input_outputs`.

**La documentación**: la parte nueva *Comfort standard 24 in `AddAccis`* de la sección 4.9.3 de
`docs/source/4_detailed use.md`, con dos ejemplos ejecutados tal como están escritos; las secciones 4.2 (los
argumentos y la tabla de los estándares), 4.2.1, 4.3, 4.6.1, 4.9 y 4.10; y un párrafo en
`docs/source/parametric_and_optimisation.rst`.

**Tests** (ninguno saltado ni rebajado): el nuevo `tests/core/test_sun2026_add_accis.py` (14 casos, dos con
EnergyPlus: los tres días de julio con los dos backends y la comprobación 4, y los tres de mayo en modo mixto, frente
al modelo de los dos pasos), dos casos nuevos en `tests/core/test_gui.py` y dos configuraciones nuevas del *golden
master* (`b23_vrf_ac_sun2026` y `b24_vrf_mm_sun2026_arguments`, 33 en total), que `runner.py write --legacy` se salta
porque accim 0.x no puede ejecutarlas. Han cambiado de especificación con esta tarea:

- `tests/core/test_sun2026_set.py`: `test_comfort_standard_24_has_no_ems_code`, que fijaba que `AddAccis`, los
  argumentos por zona, el código EMS de las consignas y la lista de la GUI rechazaban el estándar 24, pasa a llamarse
  `test_comfort_standard_24_needs_the_objects_of_its_hook`, y fija el mensaje nuevo y que los cuatro lo admiten.
- `tests/core/test_ems_code.py` y `tests/core/test_zone_arguments.py`: el caso del estándar 24 de sus tablas esperaba
  «has no EMS code». Ahora hay casos con lo que sigue sin valer (el modo de confort 3 y la categoría 85) y, en el
  segundo, uno con sus argumentos válidos.

**Queda pendiente** (`TODO.md`): el gancho más rápido del estándar 24 (los 50 s frente a 2 s de arriba); los objetivos
y restricciones; la pestaña paramétrica de la GUI; y el cuaderno. Las elecciones que no ha hecho el autor están en
`notes/decisions.md` como provisionales: las consignas estáticas como código EMS del estándar; que no tenga
temperatura de confort ni límites de aplicabilidad; cuatro argumentos con un solo valor; que el modo 2 sin
`set_offset` no dé IDF de salida; que el respaldo no sea opcional; y lo que rechazan `zone_arguments`, `modify_accis`
y los parámetros. Una entrada nueva de `TODO.md` le pregunta dos de ellas: si las horas de sus zonas deben contarse
como aplicables, y si `AddAccis` debe pedir las salidas que necesita la comprobación 4.

## 93. Un gancho más rápido para el estándar de confort 24: el SET con la función del modelo de dos nodos de pythermalcomfort

Novena de las ampliaciones del 9 de diciembre («A faster hook of comfort standard 24» de `TODO.md`). El gancho del
estándar 24 calcula las consignas por bisección del SET en cada zona y en cada paso de tiempo, y un año del modelo de
ejemplo tardaba 7 min 30 s con él, frente a 33 s con EnergyPlus solo. La entrada pedía medir primero dónde se iba el
tiempo.

**Dónde se iba** (medido el 10 de diciembre con pythermalcomfort 4.8.1). No era el modelo de dos nodos, ni la
bisección, ni las primeras llamadas de numba. Nueve décimas partes del tiempo de cada SET eran lo que `set_tmp` hace
alrededor del modelo en cada llamada: valida las entradas dos veces (en `set_tmp` y en `two_nodes_gagge`) y construye
un `numpy.vectorize` de la función compilada del modelo. Una llamada con las dos temperaturas de un paso de la
bisección tardaba 208 µs, de los que la función del modelo gastaba unos 15.

Además, tres cuartas partes de las llamadas del gancho en una simulación de tres días son las de los días de diseño
del dimensionado y sus días de calentamiento. Por eso la mayor parte del tiempo de una simulación corta no depende de
su duración.

**Qué cambia** (`accim/sim/comfort_hooks.py`).

- `standard_effective_temperature` llama directamente a la función que `set_tmp` llama para cada conjunto de entradas
  (`_gagge_two_nodes_optimized`, compilada por numba), con los mismos argumentos y con la presión de vapor calculada
  igual que en `two_nodes_gagge`. El SET es el mismo número, bit a bit; por tanto, las consignas y los resultados de
  las simulaciones no cambian.
- Esa función no forma parte de la interfaz de pythermalcomfort. Por eso el primer SET de cada proceso la compara con
  `set_tmp` en cinco conjuntos de entradas y solo la usa si coinciden. Si no está donde la tiene pythermalcomfort
  4.8.1, si admite otros argumentos o si da otro SET, accim avisa (`UserWarning`) y calcula todos los SET con
  `set_tmp`, como antes: los resultados son los mismos y las simulaciones, más lentas.
- La variable de entorno `ACCIM_SET_TMP` (cualquier valor salvo vacío y `0`) pide `set_tmp` en todos los SET, por
  ejemplo para comparar. La heredan los procesos de las simulaciones.
- Las entradas que no dan los ganchos (listas, `None`, cadenas, posturas distintas de `'sitting'` y `'standing'`)
  siguen yendo a `set_tmp`, con sus comprobaciones y sus errores.
- La bisección de los cuatro ganchos (`_bisect`) hace su aritmética con números de Python en vez de con matrices de
  numpy de dos valores: da las mismas temperaturas y tarda 0,1 ms menos.

```python
import os
from accim.sim import comfort_hooks as ch

ch.standard_effective_temperature(25.0, 25.0, 0.1, 50.0, 1.1, 0.5)   # 24.19710463905256, el SET de set_tmp
os.environ['ACCIM_SET_TMP'] = '1'   # antes del primer SET del proceso: todos los SET con set_tmp
```

**Tiempos** (el servidor sin nada más en marcha; modelo de ejemplo de dos zonas en Sevilla, EnergyPlus 25.1).

| Qué se mide | Con `set_tmp` | Ahora |
|---|---|---|
| Un SET de dos temperaturas | 208 µs | 30 µs |
| Una bisección de las dos consignas de una zona | 2,81 ms (2,96 ms con la bisección anterior) | 0,43 ms |
| La tabla de `SetSetpointHook(method='table')` | 0,25 s | 0,04 s |
| Tres días de julio con el gancho del estándar 24 (salidas por paso de tiempo) | 43 s | 14 a 15 s |
| Dos días con `'sun2026 setpoints'` (proceso propio, salidas horarias) | 44 s | 17 s |
| Un año con `'sun2026 setpoints'` | 6 min 59 s | 1 min 57 s a 2 min 1 s |

Con EnergyPlus solo, esos dos días y ese año tardan 2,2 y 34 s. Los ficheros de salida de EnergyPlus de los tres días
son los mismos, dígito a dígito, con las dos formas de calcular el SET.

**Qué no cambia y qué queda abierto.** Los días de diseño no se saltan, porque sus consignas forman parte del
dimensionado. Una tabla como la de `SetSetpointHook(method='table')` no sirve para el estándar 24, cuyas consignas
dependen de cinco entradas de cada zona en cada paso. Quedan para el autor, en una entrada nueva de `TODO.md`:

- las bisecciones de los ganchos del ATHB y del PMV, que ahora son las lentas (0,57 y 0,99 ms cada una);
- la importación de pythermalcomfort en cada proceso (de 3 a 4 s);
- las dos lecturas del modelo con eppy en cada simulación con gancho.

**Tests.** El nuevo `tests/core/test_set_function.py` (7 tests) comprueba: el SET de accim frente al de `set_tmp`, bit
a bit, en 1700 casos; la elección de la función en el primer SET de cada proceso, con el aviso y la variable de
entorno; las entradas que siguen yendo a `set_tmp`; la bisección frente a la anterior en 3000 casos; las consignas de
seis ganchos; y una simulación con EnergyPlus con los mismos resultados, dígito a dígito.

## 94. Objetivos y restricciones del confort del SET para las optimizaciones

Décima de las ampliaciones del 9 de diciembre («Objectives and constraints of the comfort of the SET for the
optimisations» de `TODO.md`). El autor pidió el 10 de diciembre dejar pendientes las tres ampliaciones no empezadas, y
el 12 de diciembre pidió continuarlas de forma autónoma; esta es la primera de las tres.

Los modelos con las consignas del SET dan tres salidas por zona, que el gancho (o su respaldo en el EMS) escribe en
cada paso de tiempo: `HoursInCausalBand_<zone>` (horas ocupadas con el SET dentro de la banda causal del estándar 24),
`TSV_causal_<zone>` (el TSV causal, 0,11·SET − 2,6) y `SETsaturated_<zone>` (horas con una consigna en un límite del
rango de temperaturas del gancho). Hasta ahora un estudio solo podía leerlas con los reductores genéricos, zona a zona
y sin ninguna comprobación.

**Qué hay de nuevo** (`accim/parametric_and_optimisation/objectives.py`).

- Tres reductores de una salida de una zona, para los dos tipos de simulación: `hours_in_causal_band` (suma de las
  horas en banda), `mean_causal_tsv` (media del TSV causal de todo el tiempo simulado, con valores por paso de tiempo,
  horarios o diarios) y `hours_at_setpoint_limit` (suma de las horas con una consigna en un límite; admite también las
  salidas de los ganchos del ATHB y del PMV). Como los del malestar a largo plazo, dan un `ValueError` si la salida no
  es la suya o si sus valores no son números finitos.
- `SetComfort`, un lector de besos del mismo tipo que `WorstPeriodDeviation`, para un objetivo o una restricción de
  una zona o del edificio en el periodo de simulación de cada evaluación. Lee también las horas ocupadas (`Occupied
  Hours_<zone>`), así que no hace falta una primera simulación para fijar la cota de una restricción.
- `RunPeriodReader`, la clase común de esos dos lectores (los que guardan el estado del modelo con el que se
  preparan).
- `set_output_readers(..., readers=[...])` (`accim/parametric_and_optimisation/main.py`): lectores de besos dados como
  objetos, que van detrás de los de los dos data frames. Así un lector de varias salidas puede ser un objetivo; antes
  solo podía ser una restricción o un `add_output`.

| Métrica de `SetComfort` | Qué da |
|---|---|
| `'hours in causal band'` | Horas ocupadas con el SET dentro de la banda (h) |
| `'hours outside causal band'` (por defecto) | Horas ocupadas con el SET fuera de la banda (h) |
| `'percentage in causal band'` y `'percentage outside causal band'` | Esas horas sobre las horas ocupadas de la evaluación (%) |
| `'mean causal TSV'` | Media del TSV causal de las horas ocupadas |
| `'mean absolute causal TSV'` | Media de su valor absoluto en las horas ocupadas |
| `'hours at setpoint limit'` | Horas, ocupadas o no, con una consigna del SET en un límite del rango (h) |

Para el edificio, las horas son la suma de las de sus zonas, y los porcentajes y las medias son los de las horas
ocupadas de todas ellas.

```python
from accim.parametric_and_optimisation.objectives import SetComfort

optim = OptimisationSimulation(..., parameters_type='sun2026 setpoints',
                               setpoints_arguments={'comfort_mode': 2, 'set_offset': 2})
optim.set_parameters(accis_params_dict={'set_offset': (1.0, 5.0)})      # K de SET desde el SET neutro
fuera = SetComfort(zone='Building', metric='hours outside causal band')
optim.set_output_readers(df_output_meter=readers_meters, readers=[fuera])
optim.set_problem(
    minimize_outputs=[True, True],          # un contador de energía y las horas fuera de la banda
    constraints=[SetComfort(metric='percentage in causal band'),
                 SetComfort(metric='hours at setpoint limit')],
    constraint_bounds=['>=90', '<=0'],
)
```

**Cómo lee `SetComfort`.** Su `setup`, que llama el evaluador de besos con su modelo, busca las zonas que tienen las
salidas, añade al modelo las que va a leer (horarias, o por paso de tiempo con `frequency='Timestep'`) y calcula
cuántas filas son del periodo de simulación. Después toma solo esas filas, sin las de los días de diseño, que
EnergyPlus simula antes. Da un `ValueError` si el modelo no tiene las salidas de la métrica (las de la banda causal
necesitan el estándar 24), no tiene la zona o no simula un único periodo. Los porcentajes y las medias dan un
`ValueError` si las zonas no tienen horas ocupadas, en vez de devolver 0 o NaN.

**Qué se midió** (12 de diciembre; modelo de ejemplo de dos zonas en Sevilla, climatización completa, EnergyPlus
25.1).

- Una semana de julio con el respaldo del EMS y los cuatro días de diseño: 115,83 de las 120 horas ocupadas del
  edificio dentro de la banda (96,53 %), un TSV causal medio de las horas ocupadas de 0,402 (el de todas las horas de
  la semana es 0,358 y 0,351 en cada zona) y ninguna hora con una consigna en un límite. Coinciden con los valores
  calculados con las salidas horarias de la evaluación, sin las 96 filas de los días de diseño. Con salidas por paso
  de tiempo salen los mismos valores (15 cifras significativas).
- Un día de julio con el gancho: 98,6 % de las horas ocupadas dentro de la banda de ±0,5 y 96,5 % dentro de la de
  ±1,0.

**Un hallazgo que afecta a las cotas.** En el modo de confort 1 las consignas son los propios límites de la banda.
Cuando una zona llega a su consigna, rebasa el límite durante algunos pasos de tiempo, y la salida los cuenta como
fuera de la banda: 20 minutos de las 24 horas ocupadas del edificio con la banda de ±0,5 y 50 minutos con la de ±1,0.
Por eso puede que ninguna evaluación cumpla una restricción del 100 % de las horas en banda. La documentación lo
explica; la salida no se ha tocado.

**Qué no cambia y qué queda abierto.** `WorstPeriodDeviation` da los mismos valores y los mismos errores (sus tests
pasan sin cambios); solo cambia la redacción de un mensaje, que ahora dice que también puede ser un objetivo. Las
simulaciones de `run_parametric_simulation` siguen sin poder leer estos lectores: dan un `ValueError` antes de
simular, que ahora dice qué hacer en su lugar (para `SetComfort`, los reductores por zona). Quedan para el autor, en
una entrada nueva de `TODO.md`:

- si `run_parametric_simulation` debe poder leer estos lectores;
- si los pasos de tiempo en que una zona rebasa el límite de la banda al llegar a su consigna deben contar como fuera
  de la banda.

**Tests.** El nuevo `tests/parametric_and_optimisation/test_set_comfort_objectives.py` (16 tests, cuatro con
EnergyPlus) comprueba: los tres reductores y sus errores; las siete métricas de `SetComfort` para una zona y para el
edificio, con resultados hechos a mano; sus errores; su `setup` con modelos reales; una evaluación de besos de una
semana con días de diseño, frente a las salidas horarias; una simulación paramétrica con los reductores, frente a los
CSV de sus simulaciones; y dos optimizaciones, una con el respaldo del EMS y otra con el gancho.

## 95. Las consignas de los ganchos en el estudio paramétrico de la interfaz gráfica

Undécima de las ampliaciones del 9 de diciembre («The parameters types of the setpoints of the SET in the parametric
tab of the GUI» de `TODO.md`), y segunda de las tres que el autor pidió continuar de forma autónoma el 12 de
diciembre.

La pestaña «8. Parametric study» de la interfaz gráfica solo hacía estudios de los modelos predefinidos y del modelo
personalizado de accim. Ahora hace también estudios básicos de las consignas que un gancho de la API de Python de
EnergyPlus da al ACCIS, con los cuatro tipos de parámetros del módulo paramétrico:

| Tipo de parámetros | Consignas | Función que prepara el modelo |
|---|---|---|
| `set setpoints` | Las del SET (sección 4.9.2) | `apply_set_setpoints` |
| `sun2026 setpoints` | Las del estándar de confort 24, la banda causal del SET (4.9.3) | `apply_sun2026_setpoints` |
| `athb setpoints` | Las del ATHB (4.9.1) | `apply_athb_setpoints` |
| `pmv hook setpoints` | El PMV de Fanger como consignas de temperatura (4.9.4) | `apply_pmv_hook_setpoints` |

**Qué hay de nuevo en la pestaña.**

- La lista de parámetros tiene los de cada tipo: las consignas y los ocupantes del gancho (`set_cooling_setpoint`,
  `set_midpoint`, `set_band`, `tsv_limit`, `set_offset`, `athb_cooling_setpoint`, `pmv_hook_clo`...), los horarios de
  los objetos People (`clothing_insulation`, `activity_level`, `air_velocity` y los de cada estación) y los argumentos
  del ACCIS que actúan sobre las consignas de un gancho (`hvac_mode`, `ventilation_control`, `setpoint_tolerance`...).
- Un marco nuevo, «Setpoints of a hook», tiene los campos de la pestaña «3. Setpoints of a hook» para los argumentos
  de la función que prepara el modelo (`setpoints_arguments`): son los valores que los parámetros no cambian. Solo se
  activan los campos de la función del tipo elegido; un campo vacío deja el valor por defecto de la función, y las
  consignas del SET hay que escribirlas, porque no tienen valor por defecto. Una nota dice qué función es y cuáles son
  sus valores por defecto.
- El plan es el conjunto completo de las opciones o una muestra de hipercubo latino de los rangos, como con el modelo
  personalizado.
- Los resultados son las sumas de los contadores de energía, como con los otros tipos.

**Qué comprueba el formulario y qué comprueba el módulo paramétrico.** El formulario (`accim/gui/forms.py`) comprueba
lo que no necesita el modelo: que `tsv_limit` tenga sus tres valores (0,5, 0,7 y 1,0) como opciones y nunca como
rango, y que, en una muestra de hipercubo latino, los rangos de una consigna de calefacción y de la de refrigeración
de su pareja no se solapen. En ese caso el módulo paramétrico se detiene antes de simular un plan con una fila de
consignas cruzadas y pide quitar esas filas del plan, cosa que la interfaz no permite; por eso el formulario rechaza
esos rangos y, para las consignas del SET, propone `set_midpoint` y `set_band`, que no pueden cruzarse. Todo lo demás
lo comprueba el propio módulo paramétrico (`set_setpoints.check_parameters`), sin repetir sus reglas en el formulario:
la tarea lo llama en cuanto el modelo tiene sus consignas, así que un valor que el modelo no admite (una consigna que
cruza la del formulario, `set_offset` en el modo de confort 1, un parámetro de los ocupantes que el gancho no lee de
los objetos People...) se muestra antes de la simulación de prueba que busca las salidas, y no después.

**Qué no cambia.** Los argumentos y los pasos de los estudios de los modelos predefinidos y del modelo personalizado
son los de antes: `parametric_arguments` solo devuelve `setpoints_arguments` con los tipos de los ganchos, y no se ha
cambiado ningún test. Las sesiones guardadas antes se abren igual; las nuevas guardan también los campos del gancho.

**Qué se midió** (12 de diciembre; modelo de ejemplo de dos zonas en Sevilla, 15 y 16 de julio, EnergyPlus 25.1; cada
estudio lanzado con la tarea de la interfaz y los argumentos de su formulario, con dos simulaciones a la vez; los
tiempos son los de la tarea entera).

| Estudio | Refrigeración (MJ) | Tiempo |
|---|---|---|
| Estándar 24 con el respaldo del EMS, `tsv_limit` 0,5 y 1,0 | 283,5 y 121,0 | 34 s |
| Estándar 24 con el gancho, `tsv_limit` 0,5 y 1,0 | 270,8 y 109,2 | 49 s |
| SET, `set_cooling_setpoint` 26 y 28 °C | 329,1 y 266,9 | 44 s |
| SET, hipercubo latino de `set_midpoint` y `set_band` (3 filas) | (filas aleatorias) | 57 s |
| ATHB, `athb_cooling_setpoint` 0,3 y 0,6 | 342,9 y 281,1 | 50 s |
| PMV del gancho, `pmv_hook_cooling_setpoint` 0,3 y 0,6 | 310,2 y 282,4 | 55 s |
| PMV del gancho, `clothing_insulation` 0,5 y 0,9 clo | 291,3 y 374,6 | 55 s |
| Estándar 24 con el gancho en modo mixto (`vrf_mm`), `tsv_limit` 0,5 y 1,0 con `hvac_mode` 0 y 2 | 295,4 y 295,4; 205,0 y 97,3 | 69 s |
| Estándar 24 con el gancho y un HVAC propio (`ex_ac`), `tsv_limit` 0,5 y 1,0 | 107,7 y 10,2 | 55 s |
| SET con un HVAC propio (`ex_ac`), `set_cooling_setpoint` 26 y 28 °C | 158,3 y 109,2 | 47 s |

Los dos valores del estudio con el respaldo del EMS son los del mismo estudio hecho con Python (el ejemplo del paso 3
de la documentación del módulo paramétrico, sección 94). El modo mixto es el tipo de script por defecto del
formulario, y `hvac_mode` es un argumento del ACCIS (0, climatización completa; 2, modo mixto). El modelo con HVAC
propio es el de las unidades PTAC de los tests del *golden master*, sin sus propias salidas.

**Un hallazgo ajeno a esta tarea.** Con ese modelo tal cual, el estudio se detiene en la simulación de prueba que
busca las salidas, con un error que no dice la causa (`AttributeError: 'NoneType' object has no attribute 'keys'`).
Ocho de sus 224 objetos `Output:Variable` tienen un horario propio (`On` en el campo Schedule Name); EnergyPlus
escribe el nombre del horario al final de sus líneas del diccionario de datos del archivo ESO, y besos no sabe leer
esas líneas. Pasa con todos los tipos de parámetros, también con los modelos predefinidos de accim, y el código de ese
camino es el de antes de esta tarea: sin esas ocho salidas, los estudios funcionan. No se ha cambiado nada; queda en
una entrada nueva de `TODO.md`.

**Qué queda abierto**, para el autor, en dos entradas nuevas de `TODO.md`:

- si la pestaña debe dar también los resultados del confort del SET de cada zona (horas ocupadas dentro de la banda
  causal, TSV causal medio y horas con una consigna en un límite), que hoy requieren Python;
- qué hacer con los modelos cuyas salidas tienen un horario propio (el hallazgo de arriba, en una entrada aparte).

**Tests.** 24 tests nuevos en `tests/core/test_gui.py` (dos con EnergyPlus): los parámetros del formulario frente a
los del módulo paramétrico; los argumentos de un estudio de cada tipo y 18 formularios que se rechazan, con sus
mensajes; la tarea, con un sustituto de la simulación que anota sus llamadas; la pestaña (campos activos con cada
tipo, notas, sesiones); un estudio del estándar 24 con el respaldo del EMS, cuyo resultado con `tsv_limit` como
argumento del formulario coincide cifra a cifra con el de `tsv_limit` como parámetro; y un estudio de las consignas
del SET con su gancho.

## 96. Un cuaderno de las consignas del SET: una simulación paramétrica y una optimización

Duodécima y última de las ampliaciones del 9 de diciembre («A notebook with a parametric simulation and an
optimisation of the setpoints of the SET» de `TODO.md`), y tercera de las tres que el autor pidió continuar de forma
autónoma el 12 de diciembre. Con ella, la entrada de las ampliaciones sale de `TODO.md`.

Los ejemplos del módulo paramétrico (`accim/sample_files/jupyter_notebooks/parametric_and_optimisation_examples`) no
tenían ningún cuaderno de las consignas del SET. Ahora tienen el tutorial
`11_set_setpoints_parametric_and_optimization.ipynb`, con su página en la documentación (una copia ejecutada de
antemano, como las demás). Usa el modelo de ejemplo de altas prestaciones en Sevilla, en climatización completa
(`vrf_ac`), y tiene dos partes:

| Parte | Tipo de parámetros | Cómo se dan las consignas | Parámetros | Resultados |
|---|---|---|---|---|
| 1. Simulación paramétrica | `set setpoints` | El gancho de la API de Python de EnergyPlus | `set_midpoint` (23 y 25 °C), `set_band` (4 y 6 K) y `set_clo` (0,5 y 1,0): 8 simulaciones | Calefacción y refrigeración, y horas con una consigna en un límite (`hours_at_setpoint_limit`) |
| 2. Optimización (NSGA-II, 12 evaluaciones, con semilla) | `sun2026 setpoints`, modo de confort 2 | El respaldo del EMS | `set_offset` (1 a 5 K) y `air_velocity_cooling_season` (0,1 a 0,8 m/s) | Objetivos: electricidad del HVAC y TSV causal absoluto medio (`SetComfort`). Restricciones: al menos el 90 % de las horas ocupadas dentro de la banda causal y ninguna hora con una consigna en un límite |

**Cómo es el cuaderno.** Sigue el estilo de la serie: una explicación antes de cada celda de código (sus argumentos,
las variables que crea y qué comprobar), las celdas de limpieza del final y ninguna salida guardada. Una función carga
y prepara el modelo para cada parte: fija el periodo de simulación (`RUN_PERIOD`, el año entero por defecto), da a los
ocupantes 0,1 m/s de velocidad del aire y un aislamiento de la ropa de 1,0 clo de octubre a marzo y de 0,5 clo de
abril a septiembre (el modelo de ejemplo tiene un 1 en esos datos), y cierra los objetos de ventilación que el modelo
tiene siempre abiertos. `RUN_PERIOD` sirve también para hacer una prueba rápida con unos pocos días.

**Qué dan sus resultados** (año entero, 12 CPU lógicas, EnergyPlus 25.2).

| Parte | Resultado |
|---|---|
| 1 | De 11510 kWh de refrigeración (consignas del SET de 22 y 28 °C, 0,5 clo) a 19984 kWh (21 y 25 °C, 1,0 clo). Una banda 2 K más alta necesita entre un 13 y un 18 % menos de refrigeración; una banda 2 K más ancha, entre un 7 y un 10 % menos; con 1,0 clo en lugar de 0,5 clo, entre un 31 y un 38 % más. Ninguna hora con una consigna en un límite |
| 2 | Diez de las doce evaluaciones son no dominadas (dos de ellas son el mismo individuo, evaluado dos veces): de 18151 kWh con un TSV absoluto medio de 0,12 (`set_offset` de 1,40 K) a 15528 kWh con 0,32 (3,75 K). Entre el 98,85 y el 99,99 % de las horas ocupadas dentro de la banda causal |

El cuaderno entero tarda unos 2 minutos (127 s con el servidor libre, y entre 128 y 144 s mientras la suite completa
corría en él): unos 51 s las ocho simulaciones con el gancho y entre 34 y 45 s las doce evaluaciones con el respaldo
del EMS. La semilla hace que la optimización dé lo mismo en cada ejecución, así que la página y el texto que explica
sus resultados coinciden siempre.

**Un arreglo que la optimización del cuaderno necesitaba.** Con más de un proceso (`processes` mayor que 1),
`run_optimisation` se detenía en la primera generación con `TypeError: 'NoneType' object is not subscriptable` si un
parámetro del estudio añade objetos al modelo. Es el caso de los parámetros de los horarios de los objetos People
(`air_velocity_cooling_season` en el cuaderno; también `clothing_insulation`, `activity_level` y `air_velocity`),
cuyos modificadores escriben objetos `Schedule:Compact`. La causa: eppy guarda el IDD en la clase de los modelos de
cada proceso, y los procesos de platypus no leen ningún modelo, sino que reciben el del evaluador serializado, así que
no tenían IDD. Ahora `set_evaluator` da al evaluador la ruta del IDD de su modelo, y cada proceso lo lee una vez antes
de su primera evaluación (`_ensure_idd_of_model`, en `accim/parametric_and_optimisation/patches.py`; 0,8 s por
proceso, con eppy 0.5.69 y con eppy 0.6.7). Con un solo proceso, y en las simulaciones paramétricas (cuyos procesos
leen sus modelos de archivos), esos parámetros ya funcionaban. El fallo solo afectaba a parámetros de la versión
1.2.0, aún sin publicar.

**Dónde aparece el cuaderno en la documentación.** En el índice de los ejemplos (que dice que se ejecuta por separado
y qué necesita: pythermalcomfort y EnergyPlus 24.2 o posterior), en la sección de las consignas del SET y en el paso 5
de `docs/source/parametric_and_optimisation.rst`, y en su tabla de temas. La página de instalación, los dos
`README.md`, la guía de la documentación (`docs/README.md`, que dice además qué necesita el cuaderno, cuánto tarda y
que fija una semilla) y el guion de exportación cuentan ya los tutoriales `00` a `11`.

**Tests.** Siete casos nuevos. Cuatro en `tests/parametric_and_optimisation/test_set_setpoints_notebook.py` (nuevo):
el formato del cuaderno, igual al de los demás; que importa nombres que accim tiene y usa parámetros y métricas del
módulo paramétrico; que su página de la documentación tiene las mismas celdas, sin errores, con sus resultados y sin
rutas del ordenador; y que su código funciona, tal cual salvo por un periodo de simulación de dos días y dos procesos
(unos 2 minutos de la suite, con EnergyPlus 25.2). Dos en
`tests/parametric_and_optimisation/test_people_inputs_parameters.py`, para el arreglo: el modificador en un proceso
que no ha leído ningún modelo, y una optimización en dos procesos cuyo resultado coincide cifra a cifra con el de una
simulación paramétrica de los mismos valores; este último falla sin el arreglo. Y el caso de la página nueva en
`tests/core/test_docs_notebook_pages.py`.

**Qué queda abierto**, para el autor, en una entrada nueva de `TODO.md`: confirmar las elecciones del cuaderno (un
tutorial y no un flujo completo, sus dos partes, la climatización completa, los ocupantes, los parámetros, los
objetivos y el presupuesto de la optimización; están en `notes/decisions.md`, como provisionales) y decidir sobre lo
que deja fuera: el modo mixto, el gancho en la optimización, las figuras, un flujo completo (`wf6`) de las consignas
del SET y los cuadernos de las consignas del ATHB y del PMV del gancho.


## 97. La simulación de prueba de las salidas con un modelo cuyas salidas tienen horario propio

Arreglo del fallo encontrado el 12 de diciembre con el estudio paramétrico de la GUI (sección 95), que tenía una
entrada en `TODO.md` y sale de él. El autor decidió ese día cómo arreglarlo: que la simulación de prueba quite el
horario de las salidas en su copia del modelo, y que el error diga la causa.

**El fallo.** El estudio de la pestaña «8. Parametric study», y `discover_available_outputs()` en un script, se
detenían con `AttributeError: 'NoneType' object has no attribute 'keys'` con un modelo cuyos objetos `Output:Variable`
tienen horario (su campo Schedule Name). Un modelo generado por DesignBuilder puede tenerlos: el de las unidades PTAC
de los tests del golden master tiene ocho, con el horario `On`.

**La causa.** EnergyPlus escribe el nombre del horario de una salida al final de su línea en el archivo ESO, y besos,
que lee los resultados de cada simulación, no entiende todas esas líneas:

| Salida con horario | Qué hace besos con su línea del ESO |
|---|---|
| Horaria o de paso de tiempo, con un horario cuyo nombre solo tiene letras, cifras y guiones bajos | La lee, con el nombre del horario dentro de la frecuencia (`Hourly,ON`) |
| Horaria o de paso de tiempo, con un horario cuyo nombre tiene espacios | No la lee (`could not match`) |
| Diaria, mensual o del periodo de simulación, con cualquier horario | No la lee (`could not match`) |

Cuando besos no puede leer un ESO, el parche de accim para esos archivos (`accim/_besos_compat.py`) avisa y devuelve
`None` para que la simulación siga. La simulación de prueba tomaba ese `None` como resultados, y de ahí el error, que
no decía la causa. Con solo salidas horarias con el horario `On` no se detenía, pero la tabla de salidas disponibles
las daba con la frecuencia `Hourly,ON`.

**Qué cambia.**

- La simulación de prueba se hace sin el horario de las salidas. Un contexto nuevo (`_outputs_without_schedule`, en
  `accim/utils/outputs.py`) deja en blanco el campo Schedule Name de los objetos `Output:Variable` mientras besos
  escribe su copia del modelo, y lo repone al terminar, también si hay un error. El modelo conserva sus horarios; solo
  la copia que se simula no los tiene. De esa simulación solo se leen los nombres de las salidas, que no dependen del
  horario. Lo usan las dos vías de `discover_available_outputs`: la del ESO (`print_available_outputs_mod`) y la de
  los archivos RDD y MDD, que no se detenía pero mostraba el aviso de besos.
- Si besos no puede leer el ESO de la simulación de prueba por otro motivo (por ejemplo, una salida de frecuencia
  `Detailed`), el error es un `RuntimeError` que dice el archivo y la línea que besos no pudo leer, y los archivos de
  la simulación se quedan en su carpeta.
- `accim.utils.identify_variable_key_pattern`, que simula un día del modelo para ver cómo nombra EnergyPlus las
  salidas de una variable, hace también su simulación sin esos horarios. Encontrado al comprobar el arreglo: si el
  modelo ya saca esa variable con un horario, la función no la encontraba (`Error: Variable '...' was not found in the
  simulation output.`). ReadVarsESO, con el que accim lee los archivos ESO, escribe el nombre del horario en la
  columna de esa salida (`BLOCK1:ZONE2:Zone Mean Air Temperature [C](Hourly:ON)`), y el lector de accim parte el
  nombre de la columna por sus últimos dos puntos.
- Los errores de un estudio también dicen la causa. Medido para este arreglo (la entrada de `TODO.md` lo tenía como no
  medido): un estudio cuyo modelo conserva una salida diaria con horario se detenía en su primera simulación con
  `TypeError: 'NoneType' object is not subscriptable`. Los estudios conservan por defecto las salidas de su modelo
  (`keep_existing_outputs=True`); la pestaña de la GUI las quita. Ahora el estudio se detiene con un `RuntimeError`
  que dice la línea del ESO, el nombre del horario y qué cambiar en el modelo: dejar en blanco el campo Schedule Name
  de sus objetos `Output:Variable`, o quitarlos. El aviso de besos dice lo mismo. Las evaluaciones que no leen
  resultados siguen como antes.

**Comprobado** (EnergyPlus 25.1, besos 2.2.3).

| Caso | Antes | Ahora |
|---|---|---|
| Simulación de prueba del modelo de ejemplo con cinco salidas con horario (horaria, diaria, mensual, del periodo y de paso de tiempo) | Se detenía (`AttributeError`) | 102 variables y 6 medidores, los mismos que sin esos horarios; el modelo conserva sus cinco horarios |
| Estudio de la GUI con el modelo PTAC tal cual (224 salidas, ocho con `On`), con los modelos predefinidos, con el estándar de confort 24 y con las consignas del SET | Se detenía (`AttributeError`) | Funciona (34, 56 y 49 s) y da, cifra a cifra, los resultados del modelo sin esas ocho salidas |
| `identify_variable_key_pattern` de una variable que el modelo saca con el horario `On`, horaria o diaria | `Error: Variable '...' was not found in the simulation output.` | `[Zone Name]`, como sin el horario |
| Estudio en un script cuyo modelo conserva una salida diaria con horario | `TypeError`, sin la causa | `RuntimeError` con la línea, el horario y qué cambiar |
| Estudio en un script cuyo modelo conserva una salida horaria con el horario `On` | Funciona | Funciona: 189,4 y 152,7 MJ de refrigeración, como antes |

**Tests.** Ocho casos nuevos. Siete en `tests/parametric_and_optimisation/test_outputs_with_schedule.py` (nuevo): el
contexto; los archivos ESO que besos lee y no lee, con su aviso y su mensaje; el error de la simulación de prueba; y,
con EnergyPlus, las simulaciones de prueba de un modelo con cinco salidas con horario, el patrón de claves de una
variable que el modelo saca con horario, un estudio cuyo modelo conserva una salida diaria con horario, y las
evaluaciones de un evaluador de besos. Uno más en `tests/core/test_gui.py`: el estudio de la pestaña con un modelo con
tres salidas con el horario `On`. Sin el arreglo fallan los ocho.

**Qué queda abierto**, para el autor, en una entrada nueva de `TODO.md`: si accim debe leer las salidas con horario en
los resultados de las simulaciones, para que un estudio pueda conservarlas. Hoy un estudio cuyo modelo conserva una
que besos no lee se detiene, ahora con un mensaje claro, y los resultados de las que sí lee quedan bajo una frecuencia
con el nombre del horario (`Hourly,ON`). El lector de accim de los archivos ESO (`read_eso_using_readvarseso`) las
lista bajo la frecuencia `Other`, con el final del nombre del horario como variable. La opción sería un parche de la
expresión regular de besos, que no se ha tomado: cambia cómo se leen los resultados de los estudios y pide decidir qué
hacer con dos salidas que solo se distinguen por el horario.


## 98. El lector de accim de los archivos ESO con salidas con horario propio

Arreglo de lo que la sección 97 dejaba abierto sobre el lector propio de accim de los archivos ESO
(`read_eso_using_readvarseso`, que lee con `read_csv_outputs` el CSV que escribe ReadVarsESO). El autor decidió el 12
de diciembre arreglarlo: que el lector reconozca las columnas de las salidas con horario y las liste con su variable y
su frecuencia. Cómo distinguir dos salidas que solo se diferencian en el horario es una elección provisional, anotada
para el autor en `notes/decisions.md`.

**El fallo.** Una salida cuyo objeto `Output:Variable` tiene horario (su campo Schedule Name; un modelo generado por
DesignBuilder puede tenerlas) aparecía en el lector bajo la frecuencia `Other`, con el final del nombre del horario
como variable (`ON)`) y el resto de la columna como clave (`BLOCK1:ZONE1:Zone Mean Air Temperature(Hourly`).

**La causa.** ReadVarsESO escribe el nombre del horario, en mayúsculas, detrás de la frecuencia de la columna de esa
salida, con dos puntos: `BLOCK1:ZONE1:Zone Mean Air Temperature [C](Hourly:ON)`. El lector tomaba la frecuencia del
final de la columna (`(Hourly)`) y partía el nombre por sus últimos dos puntos, que en esas columnas son los del
horario.

**Qué cambia.**

- Una salida con horario se lee como la misma salida sin él: está en la tabla de su frecuencia (`Hourly`, `Daily`...),
  con su clave, su variable y sus unidades.
- EnergyPlus solo saca esa salida mientras su horario está activo. Sus filas del resto del tiempo quedan sin valor
  (NaN).
- EnergyPlus trata la misma salida con y sin horario como salidas distintas, y un archivo puede tener las dos: ocurre
  con un modelo generado por DesignBuilder al que accim añade sus salidas. En ese caso la salida sin horario conserva
  su nombre, y cada una de las que tienen horario lleva el nombre del horario detrás de la variable: `Zone Operative
  Temperature (ON)`. Una salida con horario que el archivo solo tiene una vez lleva su nombre tal cual.
- Los metadatos de un archivo con salidas con horario tienen una cuarta columna, `Schedule`, con el nombre del horario
  de cada salida (vacío si no tiene).
- Los resultados de un archivo sin salidas con horario son los de antes. Las salidas de frecuencia `Detailed` siguen
  bajo `Other`, con `(Each Call)` detrás de la variable.

**Comprobado** (EnergyPlus 25.1).

| Caso | Antes | Ahora |
|---|---|---|
| Modelo de ejemplo con 11 salidas con horario, de todas las frecuencias | 19 columnas bajo `Other` | Cada una en la tabla de su frecuencia; las 17 que tienen valores, con los de antes. Solo la de frecuencia `Detailed` sigue bajo `Other`, ya con su clave y su variable |
| Modelo PTAC generado por DesignBuilder, con las salidas de accim junto a las suyas (289 salidas, ocho con `On`) | 164 horarias, 67 diarias y 24 bajo `Other` | 176 horarias y 79 diarias, ninguna bajo `Other`; las 231 de antes, con los mismos valores |
| La temperatura operativa horaria de ese modelo, que sacan accim (sin horario) y el modelo (con `On`) | La del modelo, bajo `Other` | `Zone Operative Temperature`, la de accim, y `Zone Operative Temperature (ON)`, con los mismos valores |
| `verify_accim_simulation` sobre esa simulación | Sin discrepancias | El mismo resultado y el mismo texto |
| Salidas horarias que el módulo paramétrico lee del ESO de esa simulación (`file_source='eso'`) | 164; pedida por su nombre, la temperatura media del aire de una zona no se encontraba | 176; la encuentra, con sus 48 valores |

Además, los ReadVarsESO de las cinco versiones de EnergyPlus del servidor (9.4, 9.6, 25.1, 25.2 y 26.2) escriben las
mismas columnas para el ESO del primer caso.

**Tests.** Cinco casos nuevos. Cuatro en `tests/core/test_utils_outputs_schedules.py` (nuevo): el nombre de una
columna sin el horario; un CSV con una salida de cada frecuencia con horario, que da las tablas del mismo archivo sin
los horarios; un archivo con la misma salida con y sin horario; y, con EnergyPlus 25.1, el modelo de ejemplo con ocho
salidas. Uno más en `tests/parametric_and_optimisation/test_outputs_with_schedule.py`: las salidas horarias que el
módulo paramétrico lee de un ESO con salidas con horario. Sin el arreglo fallan los cinco.

**Qué queda abierto**, para el autor, en la entrada de `TODO.md`, reescrita: si besos debe leer las salidas con
horario, para que un estudio pueda conservarlas (hoy se detiene con un mensaje que dice qué cambiar); y las elecciones
de este arreglo, que son provisionales: el nombre del horario detrás de la variable en las salidas repetidas, la
columna `Schedule` solo en los archivos que tienen esas salidas, y las salidas de frecuencia `Detailed` bajo `Other`.

## 99. Los veredictos del autor sobre las elecciones provisionales del PR 12 y las preguntas de `TODO.md`

Sin cambios de código: solo las notas, un docstring y una frase de la documentación. El autor pidió ayuda para tomar
las decisiones que le esperaban ("necesito que me ayudes a tomar las decisiones"); le presenté la lista completa en 22
puntos, cada uno con una recomendación, y contestó "Sí, todas". Los veredictos están en `notes/decisions.md` (13 de
diciembre):

- **Se aceptan como están** los nombres nuevos que ve quien usa accim (los tipos de parámetros `'athb setpoints'` y
  `'pmv hook setpoints'`; los parámetros `set_midpoint`, `set_band`, `athb_...`, `pmv_hook_...` y los de temporada de
  los horarios de los objetos People; `SetComfort` y sus métricas; los cuatro argumentos de `AddAccis` para el
  estándar 24; y la pestaña 3 de la interfaz gráfica) y el resto de las elecciones de implementación de las 14
  entradas del 9 al 12 de diciembre y de cinco de noviembre.
- **Se dejan como están**, y sus entradas salen de `TODO.md`: besos con las salidas con horario propio y las tres
  elecciones del lector de accim; las zonas del estándar 24 sin límites de aplicabilidad, y `AddAccis` sin las salidas
  del check 4; la pendiente única del respaldo del EMS; los pasos de tiempo en el límite de la banda causal, que
  cuentan como fuera; los lectores `SetComfort` y `WorstPeriodDeviation` en `run_parametric_simulation`; el confort
  del SET en la pestaña de estudios de la interfaz gráfica; los parámetros por temporada de `'apmv setpoints'` y
  `'epmv setpoints'`; las zonas con varios objetos People; los tiempos de las simulaciones con los ganchos; el
  limitador de la deriva por hora del día; y `morph_epws` con las versiones 3 y 4 del Future Weather Generator.
- **La humedad relativa que leen los ganchos** no se toca en la 1.2.0; su entrada sigue en `TODO.md` para después.
  Comprobado: EnergyPlus 25.1 da la humedad específica media de la zona como media del paso de tiempo de zona.
- **Se hace** el arreglo del análisis de sensibilidad (recordar el muestreo del plan, una semilla en `sampling_morris`
  y `SALib.sample.sobol`): es la tarea siguiente.
- **Quedan para el autor**: leer la página del cuaderno 11; enviar el aviso a eppy (el borrador está en
  `notes/BORRADOR_issue_eppy_EpBunch_repr_2026-12-13.md`, con lo medido: 733 ms para escribir un objeto
  `Schedule:Compact` con eppy 0.6.7 y 1,0 ms con eppy 0.5.69); la revisión de las consignas del ATHB en modo mixto; la
  hoja de cálculo de la tabla completa de consignas; y qué debe decir `TODO.md` del estudio del bloque F y del mensaje
  a Ruiji Sun.


## 100. El análisis de sensibilidad es el del muestreo del plan, con semilla y con `SALib.sample.sobol`

El único trabajo nuevo de los veredictos de la sección 99 (su punto 5). El autor decidió los tres cambios; cómo se
hacen son elecciones de la implementación, provisionales, anotadas en `notes/decisions.md`.

**El fallo.** `run_sensitivity_analysis` tomaba el método y el número de niveles de sus argumentos, y SALib no
distingue el plan de un muestreo del de otro. Medido con SALib 1.5.2, tres parámetros y una salida conocida (x1 + 4·x2
+ 0,5·x3²), ninguno de estos análisis da error:

| Resultados de | Analizados como | Lo que sale |
|---|---|---|
| Un plan de Morris de 16 filas | Sobol | Índices de primer orden 0,01, −0,12 y 1,43 |
| Un plan de Sobol de 64 filas | Morris | mu* de 5,72, 8,41 y 5,61 (con un plan de Morris: 1,0, 8,0 y 0,667) |
| Un plan de Morris de 4 niveles | Morris con `num_levels=6` | mu* de 1,111, 8,889 y 0,741 |
| Un plan de Sobol de dos parámetros, con las filas de segundo orden | Sobol con `calc_second_order=False` | Índices totales 0,471 y 1,374, en vez de 0,021 y 0,872 |

**Qué cambia.**

- Cada método de muestreo escribe en su plan con qué método se hizo y con qué argumentos:
  `parameters_values_df.attrs['sampling']`, por ejemplo `{'method': 'morris', 'num_samples': 10, 'num_levels': 4,
  'seed': 1}`.
- `run_parametric_simulation` lo copia a sus resultados (`outputs_param_simulation.attrs['sampling']`). Lo conservan
  los archivos Pickle y JSON de los resultados y los puntos de control de la ejecución; un CSV no tiene dónde
  guardarlo.
- `run_sensitivity_analysis` y `run_sensitivity_analysis_by_epw` toman de ahí el método y el número de niveles: ya no
  hace falta pasar `method` ni `num_levels`.
- Dan un `ValueError` si se pide otro método, otro número de niveles, `calc_second_order=False` con un plan de
  `sampling_sobol`, o si el plan es de otro muestreo (`sampling_lhs`, `sampling_full_factorial`, `sampling_full_set`).
- Los resultados que no dicen su muestreo (los de un plan propio o de un CSV, y los de accim anterior a 1.2.0) se
  analizan como antes, con los argumentos de la llamada.
- Una tabla que dice ser el plan de Sobol o de Morris tiene que tener sus filas. pandas conserva los `attrs` cuando se
  eligen filas de una tabla, así que la mitad de un plan, o los mejores resultados, seguirían diciendo que son el plan
  entero. accim cuenta las filas por edificio y archivo de clima: a un plan con otras filas lo trata como a uno que no
  dice su muestreo, con un aviso, y rechaza el análisis de unos resultados con otras filas. Solo se cuenta el número
  de filas, no su orden ni sus valores.
- `merge` deja en los resultados unidos lo que necesita su análisis (el método y los niveles), nunca el número de
  muestras ni la semilla de una de las dos sesiones.
- Los comparadores de dos ejecuciones (`compare_with` y los demás) no comparan el muestreo por defecto: los resultados
  de un plan y los del mismo plan leído de un CSV son los mismos resultados.
- `sampling_morris` y `sampling_sobol` aceptan `seed`: con ella el plan es el mismo en cada ejecución. Por defecto es
  `None`.
- `sampling_sobol` hace su plan con `SALib.sample.sobol` en vez de con `SALib.sample.saltelli`, que SALib anuncia que
  retirará. **Sus planes cambian**: tienen las mismas filas, pero no son los de accim 1.1.0 para el mismo
  `num_samples`, y sin semilla el plan es otro en cada llamada (antes era siempre el mismo).

**Por qué en el plan y no en el objeto.** La entrada de `TODO.md` decía que el objeto recordara el muestreo. Un
atributo del objeto sería el muestreo del último plan hecho, que no siempre es el que se simula:
`run_parametric_simulation(df=...)` acepta cualquier plan, y el cuaderno 05 hace uno de Sobol y otro de Morris y
simula uno de ellos. Además, los resultados cargados en otra sesión no lo tendrían.

**Otro fallo, encontrado de paso: el filtro m-n.** Con el filtro puesto, `sampling_sobol` y `sampling_morris` avisan
de que no se aplica a sus planes, y la documentación dice que no se filtran. Pero `run_parametric_simulation` filtraba
todos los planes, y `set_mn_filter` llamado después del muestreo también: de las 64 filas de un plan de Sobol quedaban
24 para simular, y sus resultados ya no eran los de un plan que SALib pueda analizar. Ahora los planes que dicen ser
de Sobol o de Morris se simulan enteros, con un aviso. Las mismas filas en un plan que no lo dice se filtran como
antes.

**Revisión independiente antes del commit.** Un subagente revisó el cambio leyendo el código y ejecutando sus propios
scripts, sin modificar nada. Encontró cinco fallos, todos reproducidos y arreglados aquí, cada uno con un test que
falla sin su arreglo:

- Las filas elegidas de un plan seguían diciendo su muestreo: el filtro m-n no se les aplicaba y sus resultados se
  analizaban sin error (los 8 mejores de los 16 resultados de un plan de Morris dan mu* de 4,208, 1,417 y 0,917; el
  plan entero, 1,0, 8,0 y 0,667). Lo arregla contar las filas.
- Los comparadores daban por distintos los resultados de un plan y los del mismo plan leído de su CSV, porque solo los
  primeros dicen su muestreo.
- `merge` dejaba el registro entero de un plan para las filas de dos planes distintos hechos con la misma llamada sin
  semilla.
- Las filas que el filtro m-n había excluido del plan anterior se quedaban guardadas con un plan de Sobol o de Morris,
  del que no se excluye ninguna.
- `sampling_morris` con una semilla que es un entero de numpy se paraba con el error de SALib.

De paso, un fallo anterior a este cambio: `run_sensitivity_analysis_by_epw` dejaba la sesión con los resultados de un
solo archivo de clima si el análisis de ese archivo se paraba.

**Segunda revisión independiente, de los arreglos.** Otro subagente revisó el cambio ya corregido, también sin
modificar nada. No encontró fallos en lo que el código calcula ni estudios que funcionaran y hayan dejado de hacerlo:
28 estudios sin planes de Sobol ni de Morris dan los mismos planes, resultados y avisos que con el código anterior. Lo
que encontró, todo reproducido:

- Arreglado: en una sesión cargada desde los resultados de varios edificios, el recuento de filas contaba el edificio
  como un parámetro más y decía que a unos resultados completos les faltaban filas.
- Arreglado: el error de los resultados sin las filas de su plan no decía cómo analizar unas filas que SALib sí puede
  analizar solas, como las primeras trayectorias de un plan de Morris en un estudio de convergencia. Ahora lo dice: se
  borra `attrs['sampling']` de esas filas y se analizan con los argumentos de la llamada.
- Arreglado, sin poder medirlo con otro pandas: el recuento de filas por edificio y archivo de clima dependía del
  valor por defecto de pandas para las columnas categóricas. Ahora pide `observed=True`.
- Documentado: un plan de Sobol o de Morris leído de un CSV no dice su muestreo, así que el filtro m-n lo filtra como
  cualquier plan propio. La documentación decía que esos planes se simulan enteros, sin esa condición.
- Sin cambiar: al reanudar una ejecución con el filtro m-n puesto y el plan leído de un CSV, el filtro anuncia las
  filas que deja de ese plan y la ejecución sigue después con el plan entero del punto de control, con el aviso que lo
  dice. Los resultados son los correctos; el mensaje del filtro habla del plan dado, no del que se simula.

**Comprobado.**

- Con las salidas lineales de un test y 128 muestras, los índices de Sobol del plan de antes quedaban como mucho a
  0,0062 de los exactos; los de los planes de 300 semillas de `SALib.sample.sobol`, como mucho a 0,043 (0,006 de
  media). La tolerancia del test, 0,08, se cumple con las 300.
- pandas 3.0.3 conserva los `attrs` de una tabla al copiarla, filtrarla, renombrar columnas y guardarla en Pickle; no
  al unirla con `merge`.
- El cuaderno 05 se ha vuelto a ejecutar con el código nuevo: sus planes llevan semilla, el análisis toma el método
  del plan y muestra el error del otro método.

**Tests.** 21 nuevos en `tests/parametric_and_optimisation/test_sampling_plans.py`, sin EnergyPlus, y tres más en
`test_mn_filter.py` (cuatro casos). Con el código del commit anterior fallan todos menos los tres que solo prueban el
módulo nuevo, y 36 piezas del código nuevo, quitadas de una en una, hacen fallar cada una algún test. Los dos tests
con EnergyPlus de `test_set_setpoints_sensitivity.py` simulaban un plan de Morris distinto en cada ejecución; ahora
simulan el de una semilla.

**Qué queda abierto**, para el autor: aceptar o cambiar las elecciones de la implementación (`notes/decisions.md`),
entre ellas guardar el muestreo en el plan y en los resultados, rechazar los planes de otros muestreos, la semilla
`None` por defecto, el arreglo del filtro m-n, contar las filas de las tablas que dicen su muestreo y que los
comparadores no lo comparen; y si `setup.py` debe pedir una versión mínima de SALib (necesita una con
`SALib.sample.sobol`; la del servidor, 1.5.2, la tiene).

## 101. El análisis de sensibilidad de unos resultados cargados dice qué le falta a la sesión

Arreglo de lo que la sección 100 dejó anotado en `TODO.md`, encontrado por su segunda revisión. El autor decidió el 13
de diciembre cómo arreglarlo: que el error diga qué falta, con su test y una frase en la documentación. La otra
opción, guardar los rangos de los parámetros junto a los resultados, no se hace. Las elecciones de la implementación
son provisionales y están en `notes/decisions.md`.

**El fallo.** Los dos análisis de sensibilidad toman los rangos de los parámetros del problema de besos de la sesión,
el que crea `set_problem()`. Una sesión que solo ha cargado resultados no lo tiene: `load_outputs_parametric` le pone
en su lugar un objeto con los nombres de los parámetros y de las salidas (con el archivo Pickle o el JSON), o nada
(con el CSV). En esa sesión, que es como la documentación carga los resultados, los dos análisis se paraban con un
error que no decía qué faltaba.

**Comprobado** con los métodos del módulo, sin simular: el modelo de ejemplo con tres rangos de las consignas del SET,
un plan de Morris de 4 trayectorias y dos climas (32 filas).

| Sesión | Antes | Ahora |
|---|---|---|
| `ParametricSimulation()` y `load_outputs_parametric` con el Pickle o el JSON | `AttributeError: 'MockProblem' object has no attribute 'inputs'`; el análisis por clima dejaba creada su carpeta, vacía | Un `ValueError` que dice qué falta; no se crea nada |
| La misma, con el CSV | `AttributeError: 'ParametricSimulation' object has no attribute 'problem'` | El mismo `ValueError` |
| Una sesión con su modelo que carga los resultados antes de definir sus parámetros | El primer `AttributeError` | El mismo `ValueError` |
| La primera (con el Pickle) y la tercera, después de llamar en ellas a `set_parameters`, `set_output_readers` y `set_problem` | Los índices de la sesión que simuló | Los mismos |
| Una sesión hecha como la del estudio que carga después los resultados (del Pickle o del CSV) | Los índices de la sesión que simuló | Los mismos |

**Qué cambia.**

- El error es un `ValueError` que dice qué falta y cómo darlo: los muestreos y el análisis de Sobol y de Morris
  necesitan los rangos de los parámetros, la sesión no tiene el problema que los contiene, y se le da con
  `set_parameters()`, `set_output_readers()` y `set_problem()`, como antes de las simulaciones. Los resultados
  cargados se conservan.
- El análisis por clima (`run_sensitivity_analysis_by_epw`) se niega antes de escribir nada; antes creaba su carpeta.
- `sampling_sobol` y `sampling_morris`, llamados con los parámetros definidos y antes de `set_problem()`, dan el mismo
  error; daban un `AttributeError`.
- Los análisis que funcionaban dan los mismos resultados.

**Cómo analizar unos resultados cargados.** Hay dos maneras, y las dos tienen su test: ejecutar el guion del estudio
hasta `set_problem()` y cargar los resultados en esa sesión, o cargar los resultados y llamar después a los tres
métodos. La documentación lo explica en *Sensitivity analysis*, y los docstrings de los dos análisis y de
`load_outputs_parametric` lo dicen también.

**Tests.** Tres nuevos y uno cambiado. Dos nuevos sin EnergyPlus en
`tests/parametric_and_optimisation/test_sampling_plans.py`: una sesión como la de la documentación con el Pickle, el
JSON y el CSV de unos resultados (el error, que nombra los tres métodos; ninguna carpeta; y los índices de la sesión
que simuló cuando se le da el problema del estudio), y los dos muestreos antes de `set_problem()`. Uno nuevo con los
métodos del módulo y el modelo de ejemplo en `tests/parametric_and_optimisation/test_set_setpoints_sensitivity.py`: la
sesión de la documentación (que conserva los resultados tal como los cargó), la hecha como la del estudio y la que
carga primero. El cambiado es el test de la sección 100 de la sesión cargada de los resultados de dos edificios, que
esperaba el error de antes. Sin el arreglo fallan los cuatro.

**Qué queda abierto**, para el autor: las elecciones provisionales de este arreglo (que el error sea un `ValueError`,
un solo texto para los muestreos y los análisis, y que el análisis por clima compruebe el problema antes que las
filas), y si aun así conviene guardar los rangos junto a los resultados. El análisis en una sesión sin modelo solo se
ha probado con los parámetros de las consignas del SET; con rangos del modelo personalizado y de las consignas de aPMV
se ha comprobado que los tres métodos funcionan en ella y que la sesión tiene después sus rangos para SALib.

## 102. Los veredictos del autor sobre el análisis de sensibilidad y la versión mínima de SALib

Después del arreglo de la sección 101, el autor pidió un repaso de las elecciones provisionales que quedaban («Sí,
prepáralo»). Fueron 15 puntos numerados, cada uno con una recomendación, y los aceptó todos el 14 de diciembre («Sí,
todas»). Los veredictos están en `notes/decisions.md`.

**Qué se acepta tal como está.** Catorce elecciones de las secciones 100 y 101, con el número que tenían en el repaso:

| N.º | Elección | Sección |
|---|---|---|
| 1 | Sin semilla, `sampling_sobol` da otro plan en cada llamada | 100 |
| 2 | Se rechaza el análisis de los resultados de otros muestreos | 100 |
| 3 | Se rechaza otro número de niveles de Morris, y `calc_second_order=False` con un plan de Sobol | 100 |
| 4 | El filtro m-n deja enteros los planes de Sobol y de Morris, con un aviso | 100 |
| 5 | Unos resultados que dicen su muestreo deben tener todas las filas de ese plan | 100 |
| 6 | El muestreo se anota en las tablas del plan y de los resultados, no en el objeto | 100 |
| 7 | Los resultados que no dicen su muestreo se analizan como antes | 100 |
| 8 | `method` y `num_levels` valen por defecto los del plan | 100 |
| 9 | Una simulación reanudada conserva el muestreo de su punto de control, y `merge` solo lo que las dos sesiones dicen igual | 100 |
| 10 | Los comparadores no comparan el muestreo por defecto | 100 |
| 12 | El error de una sesión sin su problema es un `ValueError` | 101 |
| 13 | Un solo texto de error para los análisis y para los muestreos | 101 |
| 14 | El análisis por clima comprueba el problema antes de filtrar, contar filas o crear su carpeta | 101 |
| 15 | El error nombra los tres métodos y dice que los resultados cargados se conservan | 101 |

**Qué cambia** (punto 11). `setup.py` pide `SALib>=1.4.8`; antes pedía SALib sin versión. Es la primera versión cuyas
funciones aceptan todos los argumentos que accim les pasa:

- El muestreador `SALib.sample.sobol`, que `sampling_sobol` usa desde accim 1.2.0, llega en SALib 1.4.6.
- El argumento `scaled` del análisis de Morris, que accim ya pasaba en la 1.1.0, llega en SALib 1.4.8.

Está leído en el código de SALib de cada versión (sus etiquetas v1.4.5 a v1.4.8 en GitHub), no ejecutado: accim solo
se ha ejecutado con SALib 1.5.2, la del servidor.

**Test.** Uno nuevo en `tests/parametric_and_optimisation/test_sampling_plans.py`. Comprueba el requisito de
`setup.py`, que la SALib instalada lo cumple y que sus funciones aceptan los argumentos de las cuatro llamadas de
accim a SALib, leídos de su código. Falla con el `setup.py` anterior.

**Qué queda abierto**, en una entrada nueva de `TODO.md`: ejecutar los tests del análisis de sensibilidad con SALib
1.4.8 y con la última, la 1.6.0, instaladas aparte del entorno del servidor. Se ofreció en el repaso como algo a pedir
aparte y el autor no lo pidió.

## 103. El requisito de SALib sube a la 1.5.2

El autor pidió el 22 de diciembre las ejecuciones que la sección 102 dejaba abiertas, antes de publicar la 1.2.0. Se
hicieron en su PC, en un entorno que pip creó desde `setup.py` (Python 3.14.11, numpy 2.5.5, pandas 3.1.2, scipy
1.18.1, eppy 0.6.7 y EnergyPlus 25.1), con los cuatro archivos de tests del análisis de sensibilidad (53 tests):

| SALib | Pasan | Fallan | Por qué fallan |
|---|---|---|---|
| 1.6.0, la que instala pip | 53 | 0 | |
| 1.5.2 | 53 | 0 | |
| 1.5.1 | 44 | 9 | `pandas.unique` de una lista, que pandas 3 rechaza (`SALib.util.extract_group_names`, en el análisis de Sobol) |
| 1.5.0 | 21 | 32 | Lo mismo, también en `SALib.util.compute_groups_matrix`, en el muestreo de Morris |
| 1.4.8 | 32 | 21 | `np.NAN` y `ndarray.ptp`, que NumPy 2 no tiene (los análisis de Morris y de Sobol) |

Los fallos son de esas versiones de SALib con NumPy 2 y pandas 3, no de las llamadas de accim, cuyos argumentos acepta
SALib desde la 1.4.8 (sección 102).

**Qué cambia.** `setup.py` pide `SALib>=1.5.2`, por decisión del autor de ese día (`notes/decisions.md`): es la SALib
más antigua que funciona en el entorno que pip instala hoy con accim, que es también en el que se prueba accim. SALib
1.5.2 exige NumPy 2.0 o posterior, así que instalar accim en un entorno con NumPy 1 actualiza también NumPy.

**Test.** El del requisito de `setup.py` (`test_setup_asks_for_the_salib_whose_functions_take_the_arguments_of_accim`,
de `tests/parametric_and_optimisation/test_sampling_plans.py`) comprueba ahora `>=1.5.2`. Falla con el `setup.py`
anterior.

**Documentación.** El párrafo de *Sensitivity analysis* de `docs/source/parametric_and_optimisation.rst` y la entrada
de `CHANGELOG.md` dicen el requisito nuevo y por qué.

## 104. El cuaderno de las consignas del SET, en modo mixto y con figuras de sus resultados horarios

El autor, con el enlace de la página del cuaderno 11 (sección 96) delante, pidió el 22 de diciembre una figura en la
que se vieran la temperatura, la calefacción, la refrigeración y las renovaciones de aire, y el modo mixto si hacía
falta. No cambia código de accim: cambian el cuaderno, su página, su test y los textos que lo describen. Las
elecciones son de Claude Code y están en `notes/decisions.md`, provisionales.

**Qué cambia en el cuaderno.**

- La Parte 1 (la simulación paramétrica de `'set setpoints'` con el gancho) pasa a modo mixto (`script_type="vrf_mm"`),
  con los valores por defecto del ACCIS para las ventanas. La Parte 2 (la optimización con el respaldo del EMS) sigue
  en climatización total, con los mismos resultados: `load_sample_model(full_air_conditioning=True)` deja cerrada la
  ventilación natural del modelo, como antes para las dos partes.
- La Parte 1 pide además las salidas horarias de las figuras (la temperatura exterior y, de cada zona, la temperatura
  operativa, las consignas de calefacción, refrigeración y ventilación, y las renovaciones de su ventilación natural),
  y conserva las carpetas de sus simulaciones (`keep_dirs=True`, unos 40 MB con el año), de las que
  `get_hourly_df_parametric` lee las de dos filas del plan.
- Una función del propio cuaderno, `plot_hourly_week`, dibuja con matplotlib una semana de esas dos filas: tres
  paneles por fila (temperaturas, electricidad de refrigeración y de calefacción, renovaciones), con el eje de tiempo
  común. El cuaderno la llama dos veces: la semana del 15 de enero y la del 9 de abril.
- Los textos de «Reading the result» de la Parte 1 dicen los resultados del modo mixto, y uno nuevo, «Reading the
  figures», lo que enseñan las figuras.

**Por qué no `plot_hourly_period`.** Esa función del módulo dibuja una sola variable de energía y sombrea las horas
de otra; el autor pedía ver la calefacción, la refrigeración y las renovaciones.

**Test.** `tests/parametric_and_optimisation/test_set_setpoints_notebook.py` comprueba que la Parte 1 está en modo
mixto y la 2 en climatización total, que la página tiene las dos figuras y, al ejecutar el código del cuaderno con dos
días, las salidas horarias de las dos filas (una por zona, sin las copias de las consignas sin tolerancia), que las
consignas quedan ordenadas (calefacción, ventilación, refrigeración) y los paneles de las figuras. El test ejecuta el
cuaderno con `MPLBACKEND=Agg`, sin ventanas.

**Documentación.** La página del cuaderno, ejecutada y exportada de nuevo; el párrafo que lo presenta en
`docs/source/parametric_and_optimisation.rst`; `docs/README.md` (§7.3: el tiempo, el núcleo de Jupyter que hace
falta para `run`, y qué es determinista en su página) y `CHANGELOG.md`.

## 105. Los datos de la zona de confort causal en el archivo ESO: el SET, sus consignas y sus entradas

El autor pidió el 23 de diciembre ver en el archivo ESO de una simulación todo lo de la zona de confort causal
(estándar de confort 24): las variables con las que se calcula el SET, el SET y las consignas del SET en su propia
escala, no solo como temperaturas operativas (la entrada de `TODO.md` de ese día). Las elecciones son de Claude Code
y están en `notes/decisions.md`, provisionales.

**Qué había.** Los modelos de las consignas basadas en el PMV sacan el índice de cada zona y sus consignas
(`PMV_<zona>`, `PMV Heating Setpoint_<zona>`). Los de los ganchos del SET sacaban el SET de cada zona solo con
`method='bisection'` (o sea, con el estándar 24), nunca las consignas del SET, y de las entradas del SET solo la
humedad relativa que leyó el gancho (`HookRH_<zona>`). El resto había que reconstruirlo: la temperatura del aire es la
del paso anterior y la radiante la del propio paso, así que las salidas de EnergyPlus de una fila no son las entradas
del SET de esa fila; el met, el clo y la velocidad salían de los horarios de los objetos People, que pide otra
función (`add_people_input_outputs`), o de los argumentos del gancho.

**Qué cambia** (`accim/sim/comfort_hooks.py`; los modelos de `apply_set_setpoints` y `apply_sun2026_setpoints`, y por
tanto los IDF de salida del estándar 24 de `AddAccis`):

- `SET_<zona>` (°C) sale también con la tabla de consignas (`method='table'`, el método por defecto y el de
  `'set setpoints'` en el módulo paramétrico): el gancho calcula un SET por zona y paso en los callbacks (unos 30 µs),
  con la temperatura radiante media de la zona. `SetSetpointHook.prepare()` calcula ahora un SET también con la
  tabla, antes de cargar la biblioteca de la API de EnergyPlus.
- `SET Heating Setpoint_<zona>` y `SET Cooling Setpoint_<zona>` (°C de SET; `SET_SETPOINT_OUTPUTS`, variables
  `SET_H_SP_<zona>` y `SET_C_SP_<zona>`): las consignas del SET del gancho, los mismos dos números en cada paso. En
  el estándar 24, las de su modo de confort (los límites de la banda causal en el modo 1).
- `SET Input Air Temperature_<zona>`, `SET Input Mean Radiant Temperature_<zona>` (°C), `SET Input Air
  Speed_<zona>` (m/s), `SET Input Relative Humidity_<zona>` (%), `SET Input Metabolic Rate_<zona>` (met), `SET Input
  Clothing Insulation_<zona>` (clo) y `SET Input Posture_<zona>` (1 sentado, 2 de pie): las siete entradas del SET
  de la zona tal como las usó el gancho (`SET_INPUT_OUTPUTS`; variables `SETin_MAT_<zona>`... `SETin_Posture_<zona>`).
  `set_input_outputs(zona)` da sus nombres en el orden de los argumentos de `standard_effective_temperature()`, que
  con las salidas de un paso devuelve `SET_<zona>`. Con `air_speed_heating`, la velocidad es la de las dos con la que
  se calculó el SET de la zona en ese paso. El gancho las fija a la vez que `SET_<zona>` y solo entonces: en los
  pasos en que no calcula SET (actividad 0, por ejemplo) las siete se quedan como estaban, igual que `SET_<zona>`, y
  valen 0 hasta el primer SET de cada entorno.
- Con el respaldo del EMS (`accim/sim/ems/set_feedback.py`), el programa `SetSETFeedback_<zona>` fija las consignas
  del SET cuando no corre ningún gancho; las entradas no, porque son las del gancho (el SET del respaldo es el del
  modelo Pierce de EnergyPlus). Sin gancho y sin respaldo, todo vale 0, como las demás salidas de un gancho.
- `Table` (`accim/data/postprocessing/optional_output_columns.py`) las promedia y las nombra
  `<zona>_SET Heating Setpoint (°C)`, `<zona>_SET Input Air Temperature (°C)`..., con valores de bloque y de
  edificio (menos la postura).
- La comprobación 4 de `verify_accim_simulation` (`accim/utils/verification.py`) las recalcula con el gancho que
  guarda el modelo, en las zonas que puede recalcular: `Check4_SET_H_SP`, `Check4_SET_C_SP`, `Check4_SETin_MAT`...
  `Check4_SETin_Posture`, y `Check4_SET` también con la tabla. Como antes, una zona cuyo gancho lee los ocupantes de
  los objetos People solo se comprueba si el modelo saca los horarios de esos objetos a frecuencia de paso de tiempo
  (`add_people_input_outputs`).

**La humedad de las entradas no es `HookRH_<zona>`.** La primera versión de este cambio daba por humedad del SET la
salida `HookRH_<zona>` (la que lee el gancho en cada paso) y llamaba a las otras seis `HookMAT_<zona>`... Una
revisión independiente encontró el fallo: donde el gancho no calcula SET, `SET_<zona>` y las otras entradas se
quedaban congeladas pero `HookRH_<zona>` seguía cambiando, y el SET recalculado se iba hasta 1,1 K del que sacaba el
modelo. Por eso la humedad del SET es una salida más de la familia y `HookRH_<zona>` queda como estaba.

**Qué no cambia.** Las consignas y los resultados de las simulaciones son los mismos: solo hay salidas nuevas. Los
ganchos del PMV y del ATHB siguen sacando su índice, sin consignas ni entradas. Los modelos preparados antes
funcionan igual: el gancho fija variables que no declaran, y `modify_set_setpoints` reescribe sus programas del
respaldo sin las líneas nuevas. El cuaderno 11 no cambia; su página se ha ejecutado de nuevo porque cambia el
número de salidas que imprime.

**A frecuencia horaria.** Las salidas son medias de la hora, y el SET de las medias no es la media del SET: en las
pruebas se alejó hasta 0,1 K (0,28 K en modo mixto, cuando las ventanas abren y cierran, y 1,4 K con
`air_speed_heating`, en las horas con las dos velocidades). A frecuencia de paso de tiempo coincide exactamente:
el mismo número en los 432 pasos de cada zona de seis simulaciones de tres días, entre ellas una con actividad 0
de 20 a 7 h.

**Lo que cuesta.** Con la tabla de consignas el gancho no calculaba ningún SET durante la simulación y ahora calcula
el de cada zona en cada paso (unos 30 µs cada uno), y los modelos tienen diez salidas más por zona en cada
frecuencia (nueve por bisección, que ya sacaba `SET_<zona>`). Medido el 23 de diciembre con el modelo de ejemplo de
dos zonas en Sevilla (EnergyPlus 25.1, un año a 6 pasos por hora, salidas horarias, tabla de consignas, tres veces
con cada código): las 110 columnas que ya tenían los resultados son iguales, dígito a dígito, en sus 8.760 horas; el
año tarda de 62 a 64 s (antes, de 55 a 57 s), el archivo ESO ocupa 20,6 MB (17,4 MB) y el CSV 14,7 MB (12,4 MB).

**Verificación.** La suite completa con el código final: 3.237 tests pasados y 6 omitidos (por el entorno de ese
PC), ninguno fallido; uno de los cuatro procesos de `tests/core` terminó con un *access violation* en
`test_pierce_set.py`, que no es de este cambio (`DEVLOG.md`, la entrada de ese día: un test de otro archivo simulaba
con la API dentro del proceso de pytest; corregido). La documentación compila con los mismos 52 avisos que `master`.

## 106. El relevo de la refrigeración a las ventanas en modo mixto (`changeover_temp_diff`)

> Ya no existe: desde el 28 de diciembre, su lugar es el de `mixed_mode_control='rule'` (secciones 117 y 119). Ninguna
> versión publicada lo tuvo.

El autor lo pidió el 23 de diciembre, tras comparar reglas en un año en Sevilla (sección anterior del DEVLOG de ese
día y `tools/mixed_mode_rules.py`). Las elecciones de la implementación son de Claude Code y están en
`notes/decisions.md`, provisionales.

**El problema.** En modo mixto (modo HVAC 2) las ventanas de una zona solo se abren si su sistema no calentó ni enfrió
en el paso anterior. Una zona que su batería mantiene en la consigna de refrigeración tiene carga en todos los pasos,
así que sus ventanas no se abren aunque fuera haga más fresco, y el frío sigue toda la noche.

**La opción.** Sin `changeover_temp_diff` (`None`, por defecto) nada cambia: los IDF de salida y sus resultados son
los de antes. Con él:

- `changeover_temp_diff` (K, 0 o más): las ventanas se abren también cuando la batería enfrió en el paso anterior y el
  aire exterior está esa diferencia, o más, por debajo de la zona (con las demás condiciones de las ventanas). El frío
  se para: con el relevo, el termostato de la zona se queda sin consigna de refrigeración (100 °C) en todos los pasos
  con las ventanas abiertas, también en las aperturas que no son un relevo. La calefacción no cambia: como sin el
  relevo, el termostato conserva la consigna de calefacción del último paso con las ventanas cerradas.
- `changeover_trial_tolerance` (K, 0,5) y `changeover_trial_time` (minutos, 20): la zona que una batería mantiene en
  su consigna está en ella o un poco por encima, así que el relevo se intenta con la zona hasta esa tolerancia por
  encima de la consigna, y durante la prueba las ventanas siguen abiertas con la zona hasta ahí.
- `changeover_lock_time` (minutos, 60; 0 para ninguno): cuando las ventanas abiertas se cierran porque la zona llega a
  su consigna de refrigeración, no se intenta otro relevo durante ese tiempo.
- `changeover_max_air_changes` (renovaciones por hora; 0, sin condición): el relevo solo se intenta si ese caudal de
  aire exterior podría llevarse la carga que tuvo la batería (carga × 3600 ≤ renovaciones × 1206 J/m³K × diferencia de
  temperaturas × volumen de la zona).

Los tiempos se redondean a pasos enteros. Solo actúa en el modo HVAC 2; en los días de diseño las zonas se climatizan
con las ventanas cerradas, como sin él. Vale para `vrf_mm` (la potencia de la batería de la zona) y para `ex_mm` (la
carga a la consigna de refrigeración que pide el termostato, que es negativa). No se intenta el relevo hacia unas
ventanas que no se abrirían (controles de ventilación 2 y 3 con `min_opening_factor=0` y el aire exterior
`opening_factor_max_temp_diff` o más por debajo de la zona).

**Cómo está hecho.** Módulo nuevo `accim/sim/ems/changeover.py`, con el patrón del limitador de la deriva: cinco
entradas opcionales de `SetInputData_<zona>` (`ChangeoverTempDiff`, `ChangeoverLockTime`, `ChangeoverTrialTime`,
`ChangeoverTrialTol`, `ChangeoverMaxACH`), que solo tienen las zonas con el relevo, y `set_changeover_code(idf)`, que
reescribe `ApplyAST_<zona>` y los `SetWindowOperation_<ventana>` de sus ventanas a partir de los de accim, con las
líneas del relevo. Las ventanas siguen lo que decide el programa de su zona (`ChangeoverVent_<zona>`), porque el
relevo tiene estado: los pasos que quedan de la prueba y del bloqueo y si las ventanas estaban abiertas, que el
programa `InitChangeover` pone a 0 al empezar cada entorno. `AddAccis` y `modify_accis` tienen los cinco argumentos
(también por zona, con `zone_arguments`); `modify_accis` conserva los que no se dan (y quita el
relevo con `False` desde la sección 116). Si
los programas de modo mixto de una zona no son los de esta versión de accim, la llamada da un `ValueError` y deja el
modelo como estaba.

**La verificación y el módulo paramétrico.** La comprobación 2 de `verify_accim_simulation` sigue el relevo de las
zonas que lo tienen (con las entradas de cada zona), paso a paso. El estado que dejan los días de calentamiento de un
entorno no está en los resultados, así que sus primeros pasos no se comprueban hasta que ese estado ya no puede
influir: tantos pasos seguidos como dure el mayor del bloqueo y la prueba, y uno más, sin que se pudiera intentar un
relevo ni fijar un bloqueo. Una ventana de la que no queda ningún paso comprobado (una simulación más corta que su
bloqueo) se informa como no comprobada, no como correcta. Los cinco argumentos son parámetros del módulo paramétrico,
y la pestaña del estudio paramétrico de la interfaz gráfica los lista.

**Lo que se encontró de paso en la comprobación 2, sin el relevo.** La documentación decía que una ventana que el EMS
abre tras un paso en el que la batería trabajó solo una parte daría una discrepancia falsa, y que no se había
encontrado ninguna. En un año del modelo de ejemplo con ASHRAE 55 y el control de ventilación 3 hay 939: la batería
de calor da 558 W en el primer tercio de un paso y nada después; el EMS lee su último subpaso (sin carga) y abre las
ventanas, y la comprobación lee la media (186 W) y las espera cerradas. Con EN 16798-1 y los controles de ventilación
0 y 2 no hay ninguna. Se corrigió ese mismo día, con las salidas detalladas: sección 107.

**Medido** (un año en Sevilla, 2 K y los valores por defecto, contra los mismos modelos sin relevo): en la oficina
del estudio de validación, la electricidad del sistema HVAC baja un 28 % (banda causal), un 8,4 % (EN 16798-1) y un
23 % (consignas del PMV), con 2,5 a 8,3 h por encima del límite de refrigeración (0,5 K como mucho). En el modelo de
ejemplo, cuya temperatura radiante media está 6 K por encima de la de su aire mientras la batería enfría (2 K en la
oficina), baja un 17 % y un 28 %, pero las ventanas no pueden sustituir a la batería en la mayoría de los relevos
(149 y 171 h por encima del límite, frente a 25 y 32); con `changeover_max_air_changes=10`, 48 y 50 h, y un 15 % y un
26 % menos.

**En otros climas** (los mismos dos modelos, un año): en Guangzhou, la oficina baja un 18 %, un 19 % y un 15 %, y el
modelo de ejemplo un 6 % y un 23 %; en Sídney, un 16 %, un 6 % y un 47 %, y un 15 % y un 37 %; en Montreal, donde la
refrigeración es una parte pequeña del consumo de la oficina, un 1,9 %, un 0,6 % y un 7,9 %, y un 18 % y un 23 %. El
patrón se repite en los cuatro climas: en la oficina el confort apenas cambia (12 h o menos por encima del límite, 41
con las consignas del PMV en Sídney), y en el modelo de ejemplo, cuyas ventanas no pueden con la carga de sus
baterías, el relevo cuesta de 120 a 384 h por encima del límite (de 10 a 33 sin él), que
`changeover_max_air_changes=10` deja en 10 a 50 h a cambio de 2 a 6 puntos del ahorro. El valor por defecto de ese
argumento sigue siendo 0 (sin condición), y es la primera decisión provisional que el autor debería revisar.

**Con `min_opening_factor=0`.** Con los controles de ventilación 2 y 3, ese ajuste cierra las ventanas cuando el aire
exterior está 6 K o más por debajo de la zona, y las abre poco justo por debajo. El relevo no se intenta hacia
ventanas que se quedarían cerradas, y mientras las ventanas que la regla tiene "abiertas" están cerradas así (factor
de apertura 0) la zona conserva su consigna de refrigeración, como con las ventanas cerradas (lo encontró la tercera
revisión: sin eso, una zona se fue 1,9 K por encima de su consigna en el paso siguiente a un relevo). Con las ventanas
que se abren poco el relevo sirve de poco: en un año del modelo de ejemplo (que sin el relevo no abre las ventanas en
todo el año), un 4,5 % menos de electricidad con 75 y 79 h de sus ocupantes 0,5 K o más por encima de la consigna de
refrigeración, frente a 1,5 h.

**Por qué la calefacción no se apaga.** La primera versión de ese día apagaba el termostato entero con las ventanas
abiertas (la regla `chg2` del estudio). Un año del modelo de ejemplo mostró el coste: la regla de las ventanas las
abre con cualquier temperatura exterior (salvo que `min_outdoor_temp_offset` lo limite), y sin calefacción la zona cae
por debajo de su consigna antes de que se cierren: de 18 a 175 h de sus ocupantes 0,5 K o más por debajo de la
consigna de calefacción en el año (de 2 a 44 sin el relevo), y, con el control de ventilación 3, una zona que en las
mañanas de invierno alternaba en cada paso entre las ventanas abiertas, con su aire a 9 °C, y la calefacción. Ahorraba
del 53 al 76 % de la electricidad de calefacción (que en la regla actual calienta, sobre todo, con las ventanas
abiertas), pero eso es otro cambio, que el autor no ha pedido y que queda para él. Con la calefacción como está, el
relevo no cambia nada en invierno; con la banda estrecha de las consignas del PMV, al abrirse más las ventanas, la
batería de calor trabaja más horas con ellas abiertas (483 h, 286 sin el relevo).

**Qué no cambia y qué no está.** Los modelos sin el relevo son los de antes (el relevo no cambia ninguno de los 33
archivos del golden master que ya había; cinco se reescribieron ese día por las salidas nuevas de la sección 107; hay
dos configuraciones nuevas, `b25` y `b26`). No hay histéresis en la consigna de ventilación
(una de las tres cosas que se compararon) y `print_setpoint_ems_code` no imprime sus programas. En la interfaz
gráfica, la pestaña de `AddAccis` tiene los campos de sus cinco argumentos, con los de modo mixto, y la del estudio
paramétrico los tiene como parámetros.

**Verificación.** El relevo del paquete da, columna a columna, los resultados de la misma regla tal como la escribe
el script del estudio (`tools/mixed_mode_rules.py`): 15 pares de simulaciones de un año en Sevilla (cinco casos, 52.560
filas, de 120 a 218 columnas), repetidos con el último código del día, y 200.000 pasos aleatorios en el intérprete de
Erl. La comprobación 2 no encuentra ninguna discrepancia en un año del modelo de ejemplo con el relevo en cinco
configuraciones (dos de ellas con `min_opening_factor=0`) ni en 60 simulaciones de dos días que empiezan en quince
días del verano, cuyo primer paso tiene el estado que dejan los días de calentamiento. Con EnergyPlus 9.4, sin errores
graves y sin discrepancias. Tres revisiones independientes (subagentes con una copia del árbol y EnergyPlus)
encontraron defectos, corregidos todos con tests (`notes/code-review-2026-12-22.md`, 7.21). La suite entera, con el
último código del día: 3.272 tests pasados, 6 omitidos por el entorno y ningún fallo. La documentación se construye
como antes (52 avisos, los mismos).

## 107. La comprobación de las ventanas, sin discrepancias falsas: lo que el EMS lee del sistema HVAC

Decidido sin el autor el 23 de diciembre (no podía atender y dijo que se tomaran las decisiones y se apuntaran): está
en `notes/decisions.md`, como provisional.

**El problema.** La comprobación 2 de `verify_accim_simulation` necesita saber si el sistema HVAC de la zona estaba
parado, porque el programa de las ventanas solo las abre entonces. Lo tomaba de la potencia de las baterías en el paso
anterior, que en los resultados es la media del paso. El EMS, en cambio, lee el último subpaso del sistema. Cuando una
batería trabaja solo una parte del paso (la media es mayor que 0 y el último subpaso es 0), el EMS abre las ventanas y
la comprobación las esperaba cerradas: una discrepancia falsa. La documentación lo daba como posible y no
encontrado; en un año del modelo de ejemplo con ASHRAE 55 y el control de ventilación 3 hay 939 (el 2 de enero, la
batería de calor da 558 W en el primer tercio de un paso y nada después).

**El cambio.** Con `output_type='detailed'`, en modo mixto, los modelos informan de lo que el EMS lee del sistema HVAC
de cada zona al empezar cada paso: `Cooling Coil Rate Read by the EMS_<zona>` y `Heating Coil Rate Read by the
EMS_<zona>` (con `ex_mm`, `Load to Setpoint Read by the EMS_<zona>`). Un programa nuevo, `ReadHVACSensors`, copia los
sensores cuando corren los programas del ACCIS, y las salidas son las de esas copias (cada objeto se añade si el
modelo no lo tiene, de modo que un modelo que ya tenga una parte de ellos acaba con todos). La comprobación 2 las usa
donde están. Sin ellas hace lo de antes, y lo dice en una nota del resumen. Los otros tipos de salidas no cambian, ni
los resultados de las simulaciones.

**Por qué una copia y no el sensor.** La primera versión informaba del sensor directamente, y con el ACCIS solo era
correcto (432 pasos de 432). La segunda revisión independiente de ese día mostró que falla si el modelo tiene un
programa EMS propio más tarde en el paso: EnergyPlus vuelve a leer los sensores en cada punto en el que corre algún
programa, y la salida del sensor pasa a tener lo que hace la batería en el propio paso (63 pasos de 432 distintos, y
24 discrepancias falsas). La copia la hace accim al empezar el paso y nadie más la toca.

**Medido.** Con las salidas nuevas, el año de las 939 discrepancias no tiene ninguna, y el mismo modelo con el relevo
(960 sin ellas), tampoco. Los dos motores de simulación dan los mismos resultados.

**Archivos de referencia.** Cambian, a propósito, los cinco del golden master con salidas detalladas en modo mixto
(`b02`, `b10`, `b13`, `b22` y `s02`), solo en estas salidas.

## 108. Los tests de `tests/core` ya no dependen de qué modelo lee primero su proceso

eppy lee todos los modelos de una sesión de Python con el IDD del primero, y `load_idf` y `AddAccis` rechazan un modelo
de otra versión. Casi todos los tests leen modelos de EnergyPlus 25.1; unos pocos leen primero el modelo de ejemplo de
25.2. Con los archivos en orden alfabético y en un solo proceso se lee primero uno de 25.1 y todo pasa; en un reparto
en varios procesos, el que empezaba por `test_apmv_defaults.py` fallaba los 104 tests siguientes con modelos de 25.1.
Ahora `tests/core/conftest.py` lee un modelo de 25.1 antes del primer test (donde esa versión está instalada), que es
lo que ya ocurría en el orden habitual. No cambia ningún test.

## 109. Ni calefacción ni refrigeración con las ventanas abiertas en modo mixto (`hvac_off_with_windows_open`)

El autor lo pidió el 24 de diciembre, al ver en una figura de la oficina del estudio de validación (dos días de julio
en Sevilla, con la banda causal) pasos en los que las ventanas se abren y la zona se refrigera a la vez, y tras los
que las ventanas se cierran. Lo que decidió (una opción propia, para la calefacción y la refrigeración, desactivada
por defecto) y las elecciones de Claude, provisionales, están en `notes/decisions.md`.

**El problema.** En el modo HVAC 2, `ApplyAST_<zona>` no escribe consignas en los pasos con las ventanas abiertas, así
que el termostato conserva las del último paso con ellas cerradas, que puede ser de hace horas. Cuando la zona llega a
una de ellas, su batería calienta o enfría con las ventanas abiertas, y en el paso siguiente las ventanas se cierran,
porque la batería tuvo carga, aunque la zona esté lejos de las consignas de ese momento.

**La opción.** `hvac_off_with_windows_open=True`, argumento de `AddAccis`, de `modify_accis` y de `zone_arguments` en
modo mixto (`vrf_mm` y `ex_mm`): en todos los pasos en los que alguna ventana de la zona está abierta, su termostato
tiene las consignas de una zona sin ocupantes (100 °C para la refrigeración y −100 °C para la calefacción). Con
`False`, el valor por defecto, los IDF de salida y sus resultados son los de antes. No cambia las condiciones con las
que se abren y se cierran las ventanas. Es independiente del relevo de la sección 106, que solo quita la consigna de
refrigeración: una zona puede tener una de las dos opciones, las dos o ninguna.

**Cómo está hecho.** Módulo nuevo `accim/sim/ems/hvac_off.py`: una entrada opcional de `SetInputData_<zona>`
(`HVACoffVent`), que solo tienen las zonas con la opción, y un programa propio de cada una de ellas,
`ApplyHVACoff_<zona>`, que `RunACCIS_<zona>` ejecuta justo después de los de sus ventanas. Suma los factores de
apertura que esos programas acaban de dar a las ventanas de la zona: si la suma es mayor que 0, quita las dos
consignas; si no, y hay ocupantes, escribe las de la norma de confort (hace falta con los controles de ventilación 2 y
3 y `min_opening_factor=0`, cuando el programa de la zona tiene las ventanas abiertas y un factor de apertura 0 las
cierra). Ningún programa de accim cambia, y por eso funciona igual con los del relevo. `modify_accis` con `False`
borra la entrada, el programa y su línea, y el modelo queda como antes de tenerla.

**Lo que la acompaña.** Es un parámetro del módulo paramétrico (1 y 0), una casilla de la pestaña de `AddAccis` de la
interfaz gráfica (y `True` o `False` en los argumentos de cada zona) y dos reglas de `tools/mixed_mode_rules.py`
(`accim_off` y `accim_off_chg2`). Con un tipo de script sin modo mixto, o con `setpoint_type='pmv'`, hay un
`ValueError`; si ningún IDF de salida tiene el modo HVAC 2, o si las zonas no tienen ventanas que accim abra, un
aviso.

**Medido** (un año en Sevilla, la oficina del estudio, sin la opción y con ella): las horas con las ventanas abiertas
y calefacción o refrigeración pasan a 0 en los cinco casos (eran 21,5 con la banda causal y 289 con las consignas del
PMV), y la electricidad del sistema HVAC baja un 1,2 % (banda causal), un 0,6 % (ASHRAE 55 y EN 16798-1), un 0,5 %
(consignas fijas) y un 8,2 % (consignas del PMV). El coste es el frío: nada cierra las ventanas dentro de un paso de
tiempo, y con las consignas del PMV, cuya banda es de 2 K, las horas por debajo del límite de calefacción pasan de 32
a 244; una temperatura exterior mínima que cuente (`min_outdoor_temp_offset`) lo limita. El ventilador de los sistemas
VRF sigue en marcha con las ventanas abiertas, como sin la opción.

**Las consignas adaptativas y las del aPMV.** Las adaptativas y las de los hooks ya la tienen, porque comparten los
programas. Las del aPMV, del ePMV y del PMV con termostatos de Fanger (secciones 2 y 3) no tienen modo mixto, así que
tampoco la opción: en un año del modelo de ejemplo en Sevilla, las baterías de cada zona trabajan unas 550 h con las
ventanas abiertas. `TODO.md` tiene dos tareas nuevas, que pidió el autor.

**Verificación.** La opción da, columna a columna y en los 52.560 pasos del año, los resultados de la misma regla tal
como la escribe el script del estudio (`off` y, con el relevo, `chg2`). Tests nuevos: `tests/core/test_hvac_off.py`
(22, tres de ellos con EnergyPlus) y `tests/parametric_and_optimisation/test_hvac_off_parameters.py` (2). Dos archivos
de referencia nuevos, `b27` y `b28`; ninguno de los que había cambia. La suite completa, en Linux y con EnergyPlus
25.1 (y 25.2 y 26.2 donde los pide): 3.283 tests pasan, 22 se omiten (casi todos necesitan Windows, EnergyPlus 9.6 o
el jar del generador de climas futuros) y 2 fallan, también sin este cambio, porque esperan lo que hace Windows.

## 110. Modo mixto con las consignas basadas en el PMV (aPMV, ePMV y PMV), con su relevo (`mixed_mode`)

> El relevo de este modo mixto ya no existe: desde el 28 de diciembre tiene `mixed_mode_control`, con `'default'` y
> `'rule'` (sección 119).

Son las dos tareas que la sección 109 dejó en `TODO.md`. El autor las pidió el 24 de diciembre: «Haz las tareas del
todo sobre el modo mixto con consignas adaptativas y apmv setpoints; mantén el funcionamiento actual, y añade el
funcionamiento del todo». Las consignas adaptativas no necesitaban nada (ya tienen `hvac_off_with_windows_open` y
`changeover_temp_diff`, secciones 106 y 109). El diseño es la opción (1) de la tarea; el resto son elecciones de
Claude Code, que están en `notes/decisions.md`: el autor aprobó ese mismo día las que se le plantearon (los valores
por defecto, las ventanas solo con la zona ocupada y los ventiladores en marcha), y las demás son provisionales.

**El problema.** Los modelos de `apply_apmv_setpoints()`, `apply_epmv_setpoints()` y `apply_pmv_setpoints()` (secciones
2 y 3) están totalmente climatizados: sus ventanas siguen el control del modelo y nada las relaciona con las baterías.
En un año del modelo de ejemplo en Sevilla con las consignas del aPMV, las baterías de sus dos zonas tuvieron carga
con las ventanas abiertas durante 466 y 495 horas (490 y 510 en esta sección hasta la tercera revisión, sección 114:
eran sus horas de calefacción más las de refrigeración).

**La opción.** `mixed_mode=True` en cualquiera de esas tres funciones (y en `apply_pmv_index_setpoints()`): el EMS
toma las ventanas de las zonas ocupadas (las mismas que toma el modo mixto del ACCIS) y las abre si la zona está
ocupada, su sistema HVAC no calentó ni enfrió en el paso anterior, su índice (el aPMV, el ePMV o el PMV) está por
encima de la consigna de ventilación y por debajo de la de refrigeración, el aire exterior está más frío que la zona y
más caliente que `min_outdoor_temp`, y el viento no supera `max_wind_speed`. La consigna de ventilación es el punto
medio de las dos consignas del índice más `ventilation_setpoint_offset`; el factor de apertura baja de 1 a
`min_opening_factor` entre `opening_factor_min_temp_diff` y `opening_factor_max_temp_diff`, como con los controles de
ventilación 2 y 3 del ACCIS. En los días de diseño están cerradas. Con `False`, el valor por defecto, los modelos y
sus resultados son los de antes.

**Sin HVAC con las ventanas abiertas, siempre.** Mientras las ventanas de una zona tienen apertura, su termostato no
tiene consignas. No es un argumento: este modo mixto no tiene resultados anteriores que conservar. Hizo falta algo más
que las consignas PMV de una zona sin ocupantes (−100 y 100): con ellas un termostato de Fanger mantiene el aire entre
sus temperaturas mínima y máxima (12,8 y 40 °C en los sistemas VRF de accim), y en enero las ventanas abiertas
enfriaban el aire hasta 12,8 °C y la batería calentaba con ellas abiertas. Por eso el EMS pone también las consignas
de temperatura del aire del termostato a −100 y 100 °C (los actuadores `Zone Comfort Control`) y se las devuelve en
los demás pasos.

**El relevo.** `changeover_temp_diff` (con `changeover_lock_time`, `changeover_trial_time`,
`changeover_trial_tolerance` y `changeover_max_air_changes`) es el relevo de la sección 106 para estas consignas: las
ventanas se abren también cuando la batería enfrió en el paso anterior y el aire exterior está más frío que la zona en
esa diferencia o más, y la refrigeración se detiene. La tolerancia de la prueba está en la escala del índice (0,1 por
defecto; en el ACCIS son 0,5 K), porque el EMS no conoce la temperatura que el termostato da a cada consigna PMV.

**Cómo está hecho.** Módulo nuevo `accim/sim/pmv_mixed_mode.py`. Las entradas son líneas del programa
`set_zone_input_data_<zona>` (`mixed_mode_<zona>`, `vent_sp_offset_<zona>`...; las del relevo, solo en las zonas que
lo tienen). Cada zona con ventanas tiene un programa propio, `apply_mixed_mode_<zona>`, que se ejecuta al principio de
cada paso después de los del índice, así que ningún programa de las consignas cambia. Lee lo que hizo el sistema HVAC
de las baterías del VRF de accim, o de la carga a las consignas del termostato con otro sistema. El programa
`CloseWindowsOnDesignDays` de `add_vrf_system()` deja de cerrar las ventanas de una AirflowNetwork que toma el modo
mixto, que las cierra él mismo en los días de diseño; sin AirflowNetwork conserva sus actuadores del caudal de los
objetos de ventilación natural (el modo mixto los abre con su horario, y en los días de diseño el caudal es 0 con
ambos), salvo los de un objeto asignado a una lista de zonas, que el modo mixto sustituye por un objeto por zona.
`add_mixed_mode()` se lo da a un modelo que ya tiene las consignas; en uno que ya lo tiene, las entradas pasan a ser
las de esa llamada (una zona sin `changeover_temp_diff` en ella pierde su relevo, con su salida del volumen de aire).
`set_mixed_mode_inputs()` cambia algunas entradas de todas las zonas, en cualquier orden, para el módulo paramétrico.
El modo mixto en sí no se puede quitar de un modelo.

**Lo que lo acompaña.** Sus salidas (`Ventilation Hours_<zona>`, `<índice> Ventilation Setpoint_<zona>`,
`Window Opening Factor_<zona>` y lo que el EMS leyó en cada paso); la comprobación 2 de `verify_accim_simulation()`,
que sigue la regla y el relevo de cada zona y comprueba que nada calienta ni enfría con las ventanas abiertas (con lo
que el EMS leyó del sistema al empezar el paso siguiente); los nombres de `Table`; los parámetros `pmv_mixed_mode`,
`pmv_min_outdoor_temp`, `pmv_changeover_temp_diff`... de `'apmv setpoints'` y `'epmv setpoints'` del módulo
paramétrico (con el prefijo `pmv_` porque los nombres sin él son los del ACCIS); una casilla y sus campos en la
pestaña de las consignas basadas en el PMV de la interfaz gráfica; y la sección 4.8.3 del uso detallado.

**Medido** (un año en Sevilla, el modelo de ejemplo con las consignas del aPMV, −0,5 y 0,5): con la opción, ningún
paso del año tiene una ventana abierta y una batería con carga. Sin el relevo, la electricidad del sistema HVAC es un
4 % menor que la del modelo con las ventanas siempre cerradas y un 9 % mayor que la del modelo sin modo mixto, cuyas
ventanas se abren también en las horas sin ocupantes (el modo mixto, como el del ACCIS, solo las abre con ocupantes).
Con el relevo a 2 K, un 22 % menor que la del modo mixto sin él (un 15 % menor que la del modelo sin modo mixto), con
82 y 37 horas por encima del límite de refrigeración en lugar de 17 y 10; con la condición de 10 renovaciones por
hora, un 20 % menor y sin esas horas de más. El coste es el frío, sobre todo con el relevo, que también abre las
ventanas en invierno: 93 y 102 horas por debajo del límite de calefacción (56 y 84 sin él), que `min_outdoor_temp=12`
reduce a la mitad.

**La revisión independiente.** Otro agente, que no había escrito el código, lo revisó con su propia copia y sus
propias simulaciones (`notes/code-review-2026-12-22.md`, 7.23). Encontró diez cosas, todas corregidas, cada una con su
prueba. Las dos principales: EnergyPlus se detenía con un error fatal en un modelo sin AirflowNetwork cuyo objeto de
ventilación natural está asignado a una lista de zonas, después de `add_vrf_system()` (quedaban actuadores del
programa de los días de diseño sin su objeto); y la comprobación 2 daba por buena una simulación en la que la batería
calentaba con las ventanas abiertas, porque necesitaba salidas que los modelos no piden. También encontró algo
anterior a este trabajo, arreglado después (sección 111): EnergyPlus rechazaba cualquier modelo con el ACCIS
(`setpoint_type='pmv'`) al que después se le aplicaban estas consignas, con o sin modo mixto, porque tres variables
globales del EMS quedaban declaradas dos veces.

**En otros climas.** El mismo modelo se simuló un año con otros 13 ficheros climáticos (58 años en total, de Aberdeen
y Chicago a Palmas y Ahmedabad). Con la opción, en ninguno hay un paso con una ventana abierta y una batería con
carga, y la comprobación 2 no da discrepancias en los cuatro años que se verificaron enteros. En los ocho climas más
fríos el modelo sin modo mixto tiene las ventanas abiertas con las baterías en carga entre 1.100 y 2.100 horas al año
por zona, así que el modo mixto reduce allí la electricidad del sistema HVAC entre un 21 y un 71 % (salvo en Shimla,
+7 %), y el relevo otro 22 a 52 %. La contrapartida es el frío: `min_outdoor_temp` no tiene límite por defecto, las
ventanas se abren con cualquier temperatura exterior y el aire de las zonas ocupadas llegó a −5 °C en Chicago. Con
`min_outdoor_temp=12` las horas por debajo del límite de calefacción quedan entre una décima y una tercera parte, por
un 1 a 11 % más de electricidad. La sección 4.8.3 del uso detallado tiene la tabla y recomienda darlo en esos climas.

**Verificación.** `tests/core/test_pmv_mixed_mode.py` (36 pruebas, 5 con EnergyPlus: sin ventana abierta con una
batería con carga en enero; el programa sin las consignas de temperatura del aire, que la comprobación 2 delata; el
ePMV con objetos de ventilación natural, la carga y el relevo; los dos motores, EMS y API de Python, con los mismos
resultados cifra a cifra; y `verify_accim_simulation()`),
`tests/parametric_and_optimisation/test_pmv_mixed_mode_parameters.py` (21 pruebas), 16 pruebas más de la interfaz y 3
de `Table`, y dos configuraciones nuevas del golden master (39; las 37 que había no cambian). La batería completa en
el árbol final, en Windows: `tests/core`, 2.485 pruebas pasadas y 6 omitidas;
`tests/parametric_and_optimisation`, 903 pruebas pasadas; y las pruebas como las ejecuta el flujo de GitHub, sin
EnergyPlus, 2.586 pasadas y 211 omitidas. La documentación compila con los 52 avisos de antes. Además, con EnergyPlus
y fuera de las pruebas: un año de cada fila de la tabla de la sección 4.8.3, las consignas del ePMV y del PMV, la
carga en lugar de las baterías, y EnergyPlus 9.4 y 26.2 (cinco días de mayo cada uno). Todo ello en `DEVLOG.md`.

## 111. Las consignas basadas en el PMV en un modelo del ACCIS (`setpoint_type='pmv'`): EnergyPlus lo rechazaba

Lo encontró la revisión independiente de la sección 110, en código anterior a ella (accim 1.1.0 también lo tiene).

**El problema.** EnergyPlus se detenía con cualquier modelo de `add_accis_to_idf(..., setpoint_type='pmv')` (o de
`AddAccis`), con `vrf_ac` o `vrf_mm`, al que después se le aplicaban `apply_apmv_setpoints()`,
`apply_epmv_setpoints()` o `apply_pmv_setpoints()`: «Name conflicts with an existing global variable name». El ACCIS
declara las variables globales del EMS de la temporada de refrigeración (`CoolingSeason`, `CoolSeasonStart` y
`CoolSeasonEnd`) junto con otras, varias en cada objeto, y las funciones de las consignas solo miraban el primer
nombre de cada objeto, así que las declaraban otra vez.

**El arreglo.** `_add_global_variables` (`accim/sim/pmv_index.py`) mira ahora todos los nombres de todos los objetos,
sin distinguir mayúsculas de minúsculas (EnergyPlus no las distingue), y declara cada variable una sola vez. Los
modelos sin el ACCIS no cambian.

**Por qué así y no con un error.** La alternativa era que las funciones de las consignas rechazasen con un
`ValueError` cualquier modelo con el ACCIS. Antes de decidir se midió: con las variables declaradas una vez, el modelo
del ACCIS (`vrf_ac`) con las consignas del aPMV da, en todos los pasos de una semana de julio y de una de enero, los
mismos resultados que las mismas consignas después de `add_vrf_system()` con el mismo método del aire de impulsión
(aPMV, temperaturas operativas, consignas del termostato y electricidad del sistema HVAC: ninguna diferencia). Un
modelo de `AddAccis` con `setpoint_type='pmv'` es el de `add_vrf_system()` más los programas del ACCIS, que no actúan
sobre sus termostatos de Fanger; no había motivo para rechazarlo. Cada grupo de programas fija la temporada para sí
mismo en cada paso antes de leerla, así que cada uno tiene la de sus propios argumentos. El autor aprobó la elección
ese mismo día (`notes/decisions.md`).

**Verificación.** `tests/core/test_pmv_setpoints_after_accis.py` (8 pruebas; una con EnergyPlus, que compara los dos
modelos paso a paso en dos periodos, uno de ellos a caballo del inicio de la temporada de las consignas). El golden
master compara sus 39 configuraciones con el arreglo y ninguna de las que había cambia; la batería completa está en la
sección 110.

## 112. Dos mejoras menores encontradas de paso

Salieron al escribir y revisar el modo mixto de las consignas basadas en el PMV (secciones 110 y 111).

**El agregado por defecto de los resultados horarios del módulo paramétrico.** Las tablas diarias, mensuales y del
periodo de simulación (`get_output_df()` y las demás) suman en el tiempo las columnas cuyo nombre tiene una palabra de
magnitud extensiva o ninguna que la función conozca, y promedian las temperaturas, los índices de confort, las
potencias y los coeficientes. Con esa regla se sumaban cosas que no son sumas: lo que lee el EMS
(`... Read by the EMS_<zona>`, incluida la carga a las consignas, por la palabra «load»), los factores de apertura de
las ventanas, las velocidades del viento y el volumen de aire y la superficie de las zonas. Ahora se promedian. El
resto no cambia, y `agg_funcs` sigue permitiendo dar otra función a cualquier columna. Es un cambio del resultado por
defecto de esas columnas, y queda como decisión provisional en `notes/decisions.md`.

**Las consignas aplicadas otra vez a un modelo que ya las tiene.** `apply_apmv_setpoints()`, `apply_epmv_setpoints()` y
`apply_pmv_setpoints()` no vuelven a escribir los programas del EMS de un modelo que ya los tiene, así que las
consignas, las tolerancias, los coeficientes y la temporada de una segunda llamada no se aplican. Ya era así, pero
solo se avisaba objeto por objeto («Program '...' already exists. Skipping.») y ningún aviso lo decía. Ahora lo dice
uno solo, que además indica cómo cambiarlas. De paso, los avisos de `add_vrf_system()` nombran el modelo por su
fichero y no por el texto del objeto.

**Verificación.** Una prueba de cada una (`tests/parametric_and_optimisation/test_study_integrity.py` y
`tests/core/test_pmv_index.py`) y la batería completa de la sección 110.

## 113. La comprobación 2 también vigila `hvac_off_with_windows_open` del ACCIS

Las dos revisiones independientes de la sección 110 encontraron el mismo tipo de hueco dos veces en la comprobación 2
del modo mixto de las consignas PMV: daba por buena una simulación que no cumplía lo que la opción promete. La opción
equivalente del ACCIS (sección 109), `hvac_off_with_windows_open`, tenía ese hueco entero: la comprobación 2 sigue la
apertura de las ventanas, que la opción no cambia, y nada miraba si el termostato se quedaba sin consignas ni si las
baterías paraban.

**Lo que comprueba ahora.** En las zonas con la opción (entrada `HVACoffVent` = 1, modo HVAC 2), en cada paso en que
alguna de sus ventanas tiene apertura: que los horarios de las consignas del termostato (`AHST_Sch_<zona>` y
`ACST_Sch_<zona>`) tengan −100 y 100 °C (`Check2_NoSetpoints`), y que el sistema HVAC ni caliente ni enfríe
(`Check2_CoilsOff`). Esto último se ve en lo que el EMS leyó al empezar el paso siguiente (las salidas
`... Read by the EMS_<zona>` de `output_type='detailed'`) o, sin ellas, en las salidas de las baterías en el propio
paso. Lo que no puede comprobar lo dice, como el resto de comprobaciones. La opción en sí no se ha tocado.

**Medido.** Tres años enteros del modelo de ejemplo en Sevilla con la opción en sus dos zonas (control de
ventilación 2, lo mismo con el relevo a 2 K, y ASHRAE 55 con control 0): ninguna discrepancia en los 1.390 a 7.932
pasos con ventana abierta de cada zona. Con el programa `ApplyHVACoff_<zona>` sin sus dos líneas de las consignas, en
tres días de febrero: 154 discrepancias de las consignas y 4 de las baterías; antes, ninguna.

**Verificación.** `tests/core/test_verification_hvac_off.py` (2 pruebas, una con EnergyPlus). La batería
completa en el árbol con este cambio: `tests/core`, 2.487 pruebas pasadas y 6 omitidas;
`tests/parametric_and_optimisation`, 903; las pruebas como las ejecuta el flujo de GitHub, sin EnergyPlus, 2.586
pasadas y 212 omitidas; y la documentación compila con sus 52 avisos.

## 114. Tercera y cuarta revisión del modo mixto de las consignas basadas en el PMV: lo que encontraron y lo que se corrigió

Lo escrito tras la segunda revisión (secciones 110 a 113) no tenía más revisor que sus pruebas. La noche del 24 al
25 de diciembre de 2026, un tercer revisor independiente (otro agente, con su copia del árbol y sus propias
simulaciones) lo repasó, y un cuarto repasó lo que salió de sus hallazgos. Encontraron un fallo del modo mixto, tres
del código que ya había, un rechazo que la sesión había añadido a medias (y que se retiró) y varias afirmaciones de
las notas y de la documentación que decían más de lo medido. Todo quedó confirmado y subido a la rama esa misma
noche, a petición del autor, y lo que queda por hacer está en `TODO.md`.

**El modo mixto en un modelo del ACCIS paraba EnergyPlus.** Con `AddAccis(script_type='vrf_ac',
setpoint_type='pmv')` y después `mixed_mode=True` sin relevo en todas las zonas. El relevo del modo mixto usaba una
variable interna del EMS y una salida con los mismos nombres que las del ACCIS (`ZAV_<zona>` y `Zone Air
Volume_<zona>`), y el modo mixto las quitaba de las zonas sin relevo: «ZAV_<zona> ... has not been initialized», en
el programa `SetGeoVar<zona>` del ACCIS. Ahora su variable interna se llama `mm_air_volume_<zona>`, y solo quita las
salidas que informan de sus propias variables del EMS (`_remove_former`, `accim/sim/pmv_mixed_mode.py`). El fichero
de referencia de la configuración con relevo (`s10`) cambia solo en ese nombre.

**Lo que nombra al termostato que las consignas sustituyen** (código que ya había, también en accim 1.1.0).
`apply_apmv_setpoints()`, `apply_epmv_setpoints()` y `apply_pmv_setpoints()` sustituyen el termostato de cada zona
ocupada por uno de confort térmico, y dejaban sin termostato su objeto `ZoneControl:Thermostat:OperativeTemperature`
(y `ZoneControl:Thermostat:TemperatureAndHumidity`): EnergyPlus se paraba («invalid ZoneControl:Thermostat reference
not found») con los modelos de `AddAccis` con `setpoint_type='temperature'` y con los que tienen su propio sistema de
climatización y esos objetos, como el modelo con PTAC del maestro de referencia. Ahora esos objetos se van con su
termostato. Un objeto `DemandManager:Thermostats` que nombre un termostato sustituido, con el que EnergyPlus también
se paraba, es un `ValueError` antes de cambiar nada; y un `FaultModel:ThermostatOffset` de uno de ellos, que
EnergyPlus ignora sin avisar, recibe un aviso.

**Las consignas dan el modelo de Fanger a los objetos People que no lo tienen** (decisión de la sesión, provisional;
`notes/decisions.md`). Se encontró al comprobar la corrección anterior: sin aquellos controles, EnergyPlus se paraba
a continuación por el sensor del PMV («Invalid Output:Variable or Output:Meter Name = ZONE THERMAL COMFORT FANGER
MODEL PMV»), porque solo `add_vrf_system()` y `set_pmv_input_parameters()` (a los objetos a los que da un horario)
daban ese modelo. Se añade en el primer campo vacío, junto a los modelos que tenga el objeto; si no hay campo vacío,
`ValueError` antes de cambiar nada. Los horarios del modelo de Fanger no se tocan.

**El ACCIS y los sistemas VRF de accim miran si el modelo ya tiene estas consignas antes de cambiarlo** (misma
decisión, provisional; `check_pmv_setpoints`, en `accim/sim/build.py`). Es el orden inverso de las llamadas (primero
las consignas), que tenía dos formas de parar EnergyPlus sin ningún mensaje de accim. Con
`setpoint_type='temperature'`, el ACCIS quitaba el modelo de Fanger de los objetos People, cuyo PMV leen los
programas de las consignas. Y con `setpoint_type='pmv'`, o con `add_vrf_system()`, un modelo que había recibido las
consignas sin los sistemas VRF de accim recibía un segundo termostato de confort térmico en cada zona. Los dos casos
son ahora un `ValueError` de `add_accis_to_idf()` y de `add_vrf_system()`; `AddAccis`, que trabaja sobre los IDF de
una carpeta, deja fuera ese modelo con un aviso que lo nombra y sigue con los demás (la interfaz escribe el modelo
con las consignas junto al IDF de entrada). Lo que funcionaba sigue funcionando: las consignas después de
`add_vrf_system()` y luego el ACCIS con `setpoint_type='pmv'`. Además, sin estas consignas, los sistemas VRF del
ACCIS con `setpoint_type='temperature'` avisan de los termostatos de confort térmico de un modelo, que siguen
controlando sus zonas.

**Probado y retirado.** `modify_accis()` rechazaba `hvac_off_with_windows_open` y el relevo en las zonas con
termostatos de Fanger, como hace `AddAccis` con `setpoint_type='pmv'`. La cuarta revisión mostró que eso cerraba una
de las cuatro formas de escribirlos ahí (quedaban los modificadores del módulo paramétrico, `AddAccis` con los
termostatos de confort del propio modelo y las consignas aplicadas después) y que además impedía una llamada que
repite lo que las zonas ya tienen. `modify_accis()` queda como estaba, la documentación dice lo que nadie comprueba,
y es una tarea de `TODO.md` para el autor.

**Lo que dice `Check2_CoilsOff` con la carga hasta las consignas** (sistemas existentes del ACCIS, y el modo mixto de
las consignas del PMV con un sistema que no sea el VRF de accim): la carga es lo que el termostato pide al sistema, que
es 0 por construcción cuando el termostato no tiene consignas, así que esa línea no puede fallar por sí sola, y no ve
los equipos que no siguen al termostato. No cambia lo que se comprueba: lo dice una nota al final de esa línea del
resumen, y también las cadenas de documentación y las secciones 4.2.9 y 4.6.1.

**Cifras corregidas.** Las baterías del modelo sin la opción tuvieron carga con las ventanas abiertas durante 466 y
495 horas del año en Sevilla, no 490 y 510: estas eran sus horas de calefacción más las de refrigeración, y las dos
baterías tienen carga a la vez en 23 y 15 horas. Y la sección 4.8.3 decía que el modo mixto quita «la mayoría de las
horas por debajo del límite de calefacción en todos» los climas fríos: es del 65 al 82 % en siete, y el 40 % en
Shimla. Los ocho años de referencia de esos climas se repitieron con el recuento correcto (de 1.100 a 2.100 horas,
como estaba escrito).

**La agregación por defecto de los resultados horarios** (sección 112) también promedia las columnas con «Schedule
Value» (las consignas de los termostatos y los horarios de las ventanas sin AirflowNetwork), «Expectancy Factor»,
«Correction Factor» y «Activity Level» (las salidas del ePMV y de su corrección metabólica), que todavía sumaba.

**Medido.**
- Un año de un modelo del ACCIS (`vrf_ac`) con las consignas del aPMV en modo mixto, en cuatro casos. Con
  `setpoint_type='pmv'`: sin relevo, 12.867 kWh del sistema de climatización y las ventanas abiertas 75 y 102 horas;
  con relevo a 2 K en una zona, 11.463 kWh y 813 y 108 horas; con relevo en las dos, 9.747 kWh y 822 y 867 horas. Con
  `setpoint_type='temperature'` y relevo en las dos, 9.686 kWh y 821 y 866 horas. En los cuatro: ningún error grave,
  ningún paso con una ventana abierta y una batería en carga, el termostato a −100 °C en todos los pasos con apertura,
  y `verify_accim_simulation` del año entero sin discrepancias ni nada sin comprobar. Los dos primeros paraban
  EnergyPlus antes de la corrección del modo mixto, y el cuarto antes de las otras dos.
- Un año del modelo con PTAC del maestro de referencia (`exptac`), con las consignas del PMV en modo mixto, sin relevo
  y con relevo a 2 K: 7.091 y 5.537 kWh (−21,9 %); ventanas abiertas 138 y 141 horas, y 817 y 899 horas; ningún paso
  con una ventana abierta y una batería de sus PTAC en carga; `verify_accim_simulation` de los dos años enteros, sin
  discrepancias.
- Dos días de mayo cada uno: el modelo con PTAC solo con las consignas del PMV (sus objetos People no tenían el modelo
  de Fanger); el modelo del ACCIS con `setpoint_type='temperature'` solo con las consignas del aPMV; y
  `add_vrf_system()`, las consignas y después el ACCIS con `setpoint_type='pmv'`. EnergyPlus los simula sin errores
  graves; los dos primeros grupos se paraban antes.
- La cuarta revisión comprobó además el ACCIS con consignas de temperatura seguido de estas consignas con EnergyPlus
  9.4 y 26.2, el ACCIS con los sistemas del modelo con PTAC (`ex_ac` y `ex_mm`) seguido de las consignas, un estudio
  paramétrico de las consignas con su modo mixto, y las cifras de la sección 4.8.3 contra los datos de los años.

**Verificación.** Las pruebas de lo cambiado: `tests/core/test_pmv_setpoints_after_accis.py` (15 pruebas, siete
nuevas: lo que es del ACCIS se conserva con el modo mixto, las consignas en un modelo del ACCIS con consignas de
temperatura, lo que el ACCIS y los sistemas VRF rechazan, aceptan y avisan de un modelo con estas consignas, y
`AddAccis` sobre una carpeta con uno de ellos), `tests/core/test_pmv_index.py` (14 pruebas: los controles de los
termostatos sustituidos, el gestor de demanda y el modelo de fallo que los nombran, y el modelo de Fanger),
`tests/core/test_pmv_mixed_mode.py` (37 pruebas, con cuatro días del modelo con PTAC en modo mixto con relevo),
`tests/core/test_verification_hvac_off.py` (3 pruebas, con diez días del modelo con PTAC con la opción del ACCIS) y
`test_study_integrity.py` (las columnas que se promedian). La batería completa en el árbol con estos cambios:
`tests/core`, 2.499 pruebas pasadas y 6 omitidas; `tests/parametric_and_optimisation`, 903; las pruebas como las
ejecuta el flujo de GitHub, sin EnergyPlus, 2.586 pasadas y 220 omitidas; y la documentación compila con sus 52
avisos. Lo que salió de la cuarta revisión no tiene más revisor que sus pruebas.

## 115. `hvac_off_with_windows_open` y el relevo del ACCIS se rechazan en las zonas con termostato de Fanger

Las dos opciones del modo mixto del ACCIS (secciones 106 y 109) actúan a través de las consignas de temperatura de
la zona: con una ventana abierta, el EMS pone −100 y 100 °C en los horarios de las consignas del termostato (o 100 °C
en el de refrigeración, el relevo). Una zona gobernada por un termostato de confort térmico
(`ZoneControl:Thermostat:ThermalComfort`, de Fanger, con consignas de PMV) no sigue esos horarios: la opción quedaba
escrita y la climatización seguía calentando y enfriando con las ventanas abiertas. Solo `AddAccis` la rechazaba, y
solo con `setpoint_type='pmv'`; la tercera y la cuarta revisión (sección 114) encontraron otras cuatro vías por las
que una zona así la recibía sin aviso, y lo dejaron como tarea para el autor.

**La decisión.** El autor preguntó primero si el funcionamiento mejorado del modo mixto no era aplicable a las
consignas adaptativas. Lo es, y ya lo tienen: la tarea trata solo de las zonas cuyo termostato es de PMV, cuyo modo
mixto es el de la sección 110. De las tres salidas que planteaba la tarea (rechazar, avisar o dejarlo a la
comprobación 2 y a la documentación), el autor eligió el 26 de diciembre de 2026 «Rechazar con error». Cómo se
aplica en cada vía lo decidió la sesión (`notes/decisions.md`; aceptado ese día, sección 116).

**La regla, en las dos direcciones** (`accim/sim/ems/thermal_comfort_zones.py`, nuevo). accim no da ninguna de las
dos opciones a una zona con termostato de confort térmico, ni da un termostato así a una zona del ACCIS que tenga
alguna de ellas. Siempre un `ValueError`, antes de cambiar nada del modelo:

- `modify_accis()`, en las zonas que reciben la opción en esa llamada.
- El módulo paramétrico: los modificadores `modify_HVACoffVent` (con 1) y `modify_ChangeoverTempDiff`, que escribían
  las entradas de todas las zonas directamente; y `set_parameters`, que mira los modelos del estudio al fijar los
  parámetros, para que el error no llegue en la primera simulación.
- `AddAccis`, en las zonas que conservan un termostato así una vez añadido el ACCIS, con un error que nombra el IDF
  de entrada y antes de escribir ningún IDF de salida. Con los sistemas de climatización propios del modelo y
  `existing_hvac_operative_temperature_control=True` (el valor por defecto), el ACCIS quita esos termostatos de las
  zonas ocupadas, que pasan a seguir sus consignas: ahí las opciones funcionan y se aceptan, como antes.
- Lo que da esos termostatos, sobre un modelo del ACCIS cuyas zonas tengan alguna de las opciones:
  `apply_apmv_setpoints()`, `apply_epmv_setpoints()` y `apply_pmv_setpoints()`; los sistemas VRF con
  `setpoint_type='pmv'` (`add_accis_to_idf()` y `add_vrf_system()`; `AddAccis` deja fuera ese IDF con un aviso, como
  hace con los demás modelos que el ACCIS no puede aceptar); y
  `accim.utils.convert_standard_to_comfort_thermostats()`. Estos dos últimos no estaban entre las cuatro vías de la
  tarea.

Una zona sin ese termostato acepta las dos opciones, también en un modelo en el que otra zona lo tenga
(`zone_arguments`). Lo que se rechaza es la petición: quitar la opción (`hvac_off_with_windows_open=False`) o no
nombrarla nunca da error, así que un modelo escrito a mano con la opción y el termostato se puede seguir modificando
y arreglando. El relevo se quita con `changeover_temp_diff=False` desde la sección 116; antes había que partir
del modelo sin ACCIS y añadírselo sin él.

Un termostato de confort térmico cuyo horario de tipo de control es un `Schedule:Constant` de 0 no gobierna nada
en ningún momento y no cuenta. Con cualquier otro horario sí cuenta, porque gobierna la zona siempre que el horario
no sea 0.

**La comprobación 2.** En una zona con la opción (o con el relevo) y un termostato así, `Check2_NoSetpoints` daba
por buenos los pasos con ventana abierta, porque miraba los horarios (que sí tienen −100 y 100 °C). Ahora cada uno
de esos pasos en que el termostato gobierna la zona es una discrepancia, tengan lo que tengan los horarios. Si las
salidas tienen el horario de tipo de control del termostato, solo se señalan los pasos en que no es 0; si no, la
línea del resumen dice que se toma como distinto de 0.

**Medido** (EnergyPlus 25.1, Sevilla, tres días de febrero; el modelo de ejemplo en modo mixto con EN 16798-1, la
opción en una zona y, escrito a mano, un termostato de confort térmico en ella con −0,5 y 0,5). Sus ventanas tienen
apertura en 30 pasos; en todos ellos los horarios tienen −100 y 100 °C y el termostato tiene consignas de entre 14,6
y 27,9 °C, y las baterías trabajan en 28. `Check2_NoSetpoints` señala los 30 (antes, ninguno) y `Check2_CoilsOff`
los 28.

**La revisión independiente.** Otro agente, con una copia del árbol, el árbol anterior al lado y EnergyPlus 9.4,
25.1 y 26.2, no encontró ninguna vía que se escape en unas 150 llamadas. Sí encontró cinco problemas de gravedad
media, todos corregidos con su prueba (`notes/code-review-2026-12-22.md`, 7.24):

- Un consejo del mensaje («o quite esos termostatos del modelo») dejaba la zona sin ningún termostato cuando las
  consignas PMV habían sustituido al de temperatura: EnergyPlus terminaba sin errores y ninguna batería trabajaba.
  El mensaje ya no lo dice.
- El consejo para el relevo («vuelva a añadir el ACCIS sin él») no funcionaba: el ACCIS añadido de nuevo al mismo
  modelo conserva el relevo. El mensaje pasó a decir lo que sí funcionaba, partir del modelo sin ACCIS, y desde la
  sección 116 dice `changeover_temp_diff=False`.
- Un termostato de confort térmico que no gobierna nada (horario de tipo de control a 0) se rechazaba, y la
  comprobación 2 señalaba 78 pasos de una simulación correcta. Ahora no cuenta el que tiene un `Schedule:Constant`
  de 0, y la comprobación 2 lee los valores de ese horario si están en las salidas.
- La comprobación 2 daba por buena una zona con el relevo y un termostato así (en una semana de julio, 199 pasos con
  ventana abierta y la batería de frío trabajando en 53). Ahora los señala.
- `set_parameters` con una lista vacía de modelos daba un `AttributeError`.

Y varios menores: el módulo paramétrico mira todos los modelos del estudio antes de aplicar las consignas al
primero, sus mensajes nombran el modelo y llevan su propio consejo, la tarea del estudio paramétrico de la interfaz
rechaza antes de su simulación de prueba, y `modify_ChangeoverTempDiff(idf, None)` da un `ValueError` (escribía
«= None»). Dos fallos del código que ya había quedaron como tareas en `TODO.md`, y se corrigen en la sección 116:
`accim.utils.convert_standard_to_comfort_thermostats()` da un `TypeError` con cualquier modelo que tenga un
termostato de doble consigna, y `AddAccis` sobre un IDF de salida de `AddAccis` con alguna de las opciones quita
sus entradas y deja su código, con lo que EnergyPlus se para.

**Verificación.** `tests/core/test_thermal_comfort_zones.py` (19 pruebas: 7 con modelos ficticios, que también corren
sin EnergyPlus, y una que simula tres días) y
`tests/parametric_and_optimisation/test_thermal_comfort_zone_parameters.py` (7, tres de ellas sin EnergyPlus). Las
baterías completas en el árbol final: `tests/core`, 2.518 pruebas pasadas y 6 omitidas;
`tests/parametric_and_optimisation`, 910; las pruebas como las ejecuta el flujo de GitHub, sin EnergyPlus, 2.596 pasadas
y 231 omitidas; y la documentación compila con sus 52 avisos. Lo que se escribió tras la revisión no tiene más revisor
que sus pruebas.

## 116. Tareas pendientes cerradas el 26 de diciembre, con las decisiones que esperaban al autor

El autor pidió el 26 de diciembre seguir con las tareas pendientes de forma autónoma, tomar las decisiones en su lugar
y registrarlo todo. Las decisiones, con su motivo y lo que haría falta para cambiarlas, están en una tabla de
`notes/decisions.md` (el registro de ese día). También quedan aceptadas las que las secciones anteriores llaman
provisionales, las de los registros del 23 al 26 de diciembre, salvo lo que cambia aquí. Lo que cambia en el código:

**`AddAccis` sobre un IDF de salida de `AddAccis`** (`accim/sim/ems/previous_accis.py`, nuevo). Las opciones de la
llamada anterior que tienen código EMS propio (`changeover_temp_diff`, `hvac_off_with_windows_open`, `drift_mode`,
`report_hours_below`, `report_long_term_discomfort`, `add_building_averages`, las lecturas del HVAC de
`output_type='detailed'` y los valores del fichero climático `epw`) se quitan antes, y los IDF de salida son los que se
obtienen del modelo sin ACCIS. Antes su código se quedaba sin sus entradas y, con las tres primeras, EnergyPlus se
paraba. Los modelos con el ACCIS de otro `script_type`, con el de accim 0.x, 1.0.0 o 1.1.0, o con un hook se dejan fuera
con un aviso que dice por qué (`AddAccis`), o dan un `ValueError` (`add_accis_to_idf()`, que en los demás casos conserva
las opciones del modelo, como hacía). Lo que la llamada anterior cambió en el HVAC se queda, con un aviso si la nueva
pide otra cosa. Comprobado con las 28 configuraciones de `AddAccis` del *golden master*: al aplicarles otra vez su
propia llamada sale el mismo modelo, salvo en `b24`, que lleva un hook y se deja fuera.

**`accim.utils.convert_standard_to_comfort_thermostats()`** fallaba con cualquier modelo. Está escrita de nuevo, con
sus primeras pruebas: convierte los termostatos de doble consigna, también los de una `ZoneList`, y avisa de los que
deja como están (los de zonas sin ocupantes, los de zonas que ya tienen uno de confort térmico y los que no son de doble
consigna).

**La comprobación 2 de `verify_accim_simulation()`** vigila también que el termostato recupere sus consignas con las
ventanas cerradas (`Check2_SetpointsBack`): las del EMS si la zona está ocupada, y −100 y 100 °C si no. Ninguna
discrepancia en 11 configuraciones del modelo de ejemplo en cinco meses del año.

**`modify_accis(changeover_temp_diff=False)`** quita el relevo, como `hvac_off_with_windows_open=False` quita su opción:
los programas de las zonas quedan como estaban sin él.

**Los sistemas VRF sustituyen a los termostatos de confort térmico del modelo**, con un aviso que los nombra
(`remove_comfort_thermostats` de `accim/sim/hvac/vrf.py`). Antes se quedaban: con consignas de temperatura gobernaban
ellos las zonas, y con consignas PMV EnergyPlus se paraba. En dos días de julio, las dos zonas del modelo de ejemplo se
enfriaban más de 0,5 K por debajo de su consigna en 253 y 247 de los 288 pasos; ahora en ninguno, y los resultados son
los del modelo sin esos termostatos.

**Los termostatos del modelo, en un solo sitio** (`accim/sim/hvac/thermostats.py`, nuevo; sección 4.1.4 del uso
detallado, nueva). Los objetos que nombran un termostato que accim sustituye se van con él (los controles de temperatura
operativa y de humedad, con los que EnergyPlus se paraba si los termostatos no se llamaban `<zona> Thermostat`), dan un
error antes de tocar el modelo (`DemandManager:Thermostats`) o un aviso (`FaultModel:ThermostatOffset`). El termostato
de confort térmico de una `ZoneList` se sustituye por uno por zona; dos zonas que compartían su objeto de consignas PMV
seguían las de la última, y ahora cada una tiene el suyo; y con `ex_ac` y `ex_mm`, las zonas que solo tenían un
termostato de confort térmico reciben uno de temperatura, porque se quedaban sin ninguno. Los termostatos por etapas
(`StagedDualSetpoint`) mandan sobre cualquier otro: los VRF los quitan, y las consignas basadas en el PMV avisan de
ellos.

**EnergyPlus 25.1 se paraba al azar, sin mensaje, con algunos modelos de accim.** Es un fallo suyo: si alguna zona tiene
control de temperatura operativa, que accim añade a los termostatos de los HVAC existentes, lee también el termostato de
las zonas con equipos de HVAC que no lo tienen (las que solo tienen un extractor, por ejemplo), fuera de su lista. Pasa
también sin accim: 14 de 36 simulaciones de un modelo. accim da a esas zonas un termostato que no controla nada
(`<zona> Idle Thermostat`): con él no se paró ninguna de 24 simulaciones de cuatro modelos, frente a 11 de 24 sin él, y
los resultados de las demás son exactamente los mismos.

**Las consignas basadas en el PMV en los días de diseño.** Cambia resultados. Las zonas solo tenían consignas con
ocupantes, y casi ningún modelo los tiene en su día de diseño de invierno, así que EnergyPlus dimensionaba la
calefacción para nada o casi nada. Ahora las tienen siempre en los días de diseño, como las del ACCIS, y en aire
acondicionado completo las ventanas del modelo se cierran esos días:

| Carga de calefacción de diseño (W) | Antes | Ahora |
|---|---|---|
| Modelo de ejemplo con los VRF de accim | 958 y 847 | 2.927 y 2.529 |
| Oficina pequeña con sus bombas de calor | 0 en sus cinco zonas | 582 a 2.100 |
| Modelo con PTAC | 206 y 161 | 4.125 y 2.485 |
| `5ZoneAirCooled` de EnergyPlus | 0 a 351 | 2.327 a 5.642 |

El efecto depende de cómo se dimensionen los equipos. En `5ZoneAirCooled` en Chicago, cuyas baterías de recalentamiento
tenían 0 W, las zonas pasaban en enero entre 54 y 239 de sus 253 horas ocupadas por debajo del límite de calefacción, y
ahora entre 18 y 23. Con los VRF de accim, que se dimensionan por la refrigeración, los equipos son entre un 4 y un 13 %
más pequeños y la energía cambia un 3 % como mucho.

**Las ventanas de las zonas climatizadas sin ocupantes, en los días de diseño del modo mixto** con el HVAC del modelo
(`ex_mm` y `mixed_mode=True` de las consignas basadas en el PMV). Cambia resultados. El modo mixto solo cerraba las de
las zonas ocupadas: una zona sin ocupantes con ventanas abiertas tenía 493 kW de carga de calefacción de diseño, que son
3,9 kW con ellas cerradas, como están ahora. Las cierra el programa `CloseWindowsOnDesignDays`, en el que cada llamada
de accim deja las ventanas que tendría sin las anteriores. Por eso el modo mixto de las consignas basadas en el PMV le
quita ahora también los objetos de ventilación natural (la sección 110 dice que los conservaba), que cierra él mismo
esos días: los resultados son los mismos.

**Un fallo de EnergyPlus en las zonas con varios grupos de ocupantes** (`accim/sim/hvac/comfort_averages.py`, nuevo).
Cambia resultados. De la versión 22.2 a la 26.2, EnergyPlus calcula mal el PMV medio de los grupos en los termostatos de
confort térmico de todas esas zonas menos la primera, porque no pone a cero el número de ocupantes de una zona a otra:
la consigna de refrigeración de una zona de 20 personas, después de otra de 11, era de 19,98 °C en vez de 30,97 °C, o
EnergyPlus se paraba. En esas versiones, y solo en los modelos con dos o más zonas así, el termostato de cada una sigue
al grupo con más ocupantes, con un aviso. Ni este fallo ni el de las simulaciones que se paran se han comunicado a los
desarrolladores de EnergyPlus: eso le corresponde al autor.

**Los resultados horarios del módulo paramétrico, agregados por sus unidades** (`hourly.py`). Cambia las tablas por día,
mes y periodo. Antes decidían las palabras del nombre, también las de la zona: un COP de 4 salía 192 tras 48 horas, y se
sumaba la humedad relativa de una zona llamada «Loading dock», sin aviso. Ahora decide la unidad de cada salida, las de
EnergyPlus sin unidad se promedian, y las palabras solo cuentan si la unidad no lo dice; `agg_funcs` permite elegir,
como antes. Contrastado con el tipo que EnergyPlus da a cada salida, de la versión 8.9 a la 26.2: antes no coincidían
entre 486 y 613 de unas 2.800 a 3.100, y ahora entre 12 y 19.

**Rechazos y avisos.** El ACCIS en modo mixto rechaza un modelo con el modo mixto de las consignas basadas en el PMV
(los dos abrían las ventanas y ganaba el último); `set_pmv_input_parameters()` da un error cuando un objeto `People` no
tiene campo libre para el modelo de Fanger, en vez de sustituir el primero; dos zonas cuyos nombres solo se distinguen
en caracteres que el EMS no admite son un error también con esas consignas (una se quedaba sin control); hay un aviso
para las zonas sin HVAC; y una optimización con modelos de eppy da un `TypeError` que dice cómo leerlos.

**La humedad relativa que leen los hooks.** Faltaba medir el de la ATHB. Calcularla con la humedad absoluta media de la
zona, en vez de leer su sensor, cambia la electricidad del HVAC de un año en Sevilla un −0,89 % en modo mixto, un
+0,02 % con el relevo y `hvac_off_with_windows_open`, y un −0,13 % en aire acondicionado completo. Una semana suelta
puede cambiar hasta un 22 %, porque las dos simulaciones siguen caminos distintos durante días. Los hooks siguen leyendo
su sensor.

**Las consignas de la ATHB en modo mixto (A4)**, repasadas con 32 simulaciones: el diseño del autor de noviembre se
queda como está.

**Queda pendiente del autor: el confort como condición del relevo.** Esa misma tarde, al ver un año del modelo de
ejemplo en Sevilla con las dos opciones, el autor dijo que lo más importante es que las horas queden dentro de
confort, con ventilación o con aire acondicionado. Con los valores por defecto quedaban fuera 650 de las 6.264 horas
ocupadas, frente a 154 del modo mixto de siempre; con `changeover_max_air_changes=10` y sin
`hvac_off_with_windows_open`, 161, con un 13 % menos de electricidad (control de ventilación 3). Los datos y la
propuesta están en `TODO.md`; el código no ha cambiado.

**Revisiones independientes.** Tres: dos de todo el trabajo, con 23 hallazgos (uno repetido), y una de sus correcciones,
con siete más, ninguno grave. Están corregidos, o documentados donde no había nada que cambiar, salvo uno que queda como
tarea: un modelo con una variable del EMS llamada `DesignDay`.

**Verificación.** La batería completa, sobre una copia congelada del árbol final: 2.619 pruebas pasadas y
6 omitidas en `tests/core` (antes 2.518) y 917 pasadas en `tests/parametric_and_optimisation` (antes 910),
sin fallos; sin EnergyPlus, como en GitHub, 2.609 pasadas y 262 omitidas; y la documentación, con los 52
avisos de siempre. Del *golden master* cambian cuatro ficheros (`s07`, `s08`, `s10` y `s11`): una línea por zona, y en
`s11` también el programa de los días de diseño, que se va.

## 117. El modo mixto tiene tres modos (`mixed_mode_control`), y dos errores corregidos en el de siempre

> Desde el 28 de diciembre son dos: `'trial_and_lock'` y sus cinco `changeover_...` ya no existen (sección 119). Lo que
> sigue es lo que se hizo el 27.

Decidido por el autor el 27 de diciembre, tras ver un año del modelo de ejemplo en Sevilla: la regla nueva pasa a ser el
modo mejorado, la prueba con bloqueo se conserva, claramente separada y hecha sobre el VST, y se corrigen los dos errores
encontrados en el modo por defecto.

**Un solo argumento.** `mixed_mode_control`, en `AddAccis`, `modify_accis` y `zone_arguments`
(`accim/sim/ems/mixed_mode_control.py`, nuevo):

| Valor | Cuándo abren las ventanas de una zona que se está refrigerando | Parámetros |
|---|---|---|
| `'default'` | Nunca mientras la batería tenga carga, como siempre | `hvac_off_with_windows_open` |
| `'rule'` | Cuando las temperaturas dicen que la zona seguiría entre sus consignas | Ninguno |
| `'trial_and_lock'` | La batería baja la zona al VST y desde ahí se prueban las ventanas; si fallan, se bloquea un tiempo | Los cinco `changeover_...` |

En los dos nuevos, la climatización de la zona está siempre parada con sus ventanas abiertas. Los `changeover_...` sin
`'trial_and_lock'` son un `ValueError`. Las zonas con `'default'` conservan sus programas.

**La regla** (`accim/sim/ems/window_rule.py`, nuevo) compara en cada timestep la temperatura exterior con las del aire, las
superficies y la operativa de la zona, y con sus consignas. Estima la temperatura más alta que tendría la zona con las
ventanas abiertas a partir de lo que esa misma zona hizo la última vez que las abrió. La salida `Window Decision_<zone>`
dice en cada timestep qué condición impide abrir.

**La prueba con bloqueo** (`accim/sim/ems/changeover.py`) se hacía sobre la consigna de refrigeración, donde falla en
cuanto la zona se calienta un poco. Ahora la batería baja antes la zona al VST.

**Los dos errores del modo por defecto.** Con las normas 4, 5 y 6 fuera de sus límites de aplicación, el VST era 0 °C y las
ventanas enfriaban la zona hasta la consigna de calefacción; ahora es la media de las dos consignas más
`ventilation_setpoint_offset`. Y con `ventilation_control` 2 o 3 y el exterior a 0 °C o menos, el factor de apertura
sumaba las dos temperaturas en vez de restarlas; el mismo error estaba en la comprobación 2.

**Resultados**, un año en Sevilla (EN 16798-1, categoría II), en kWh de electricidad de la climatización:

| | Control de ventilación 0 | 2 | Cambios de la batería a las ventanas que pasan la consigna |
|---|---|---|---|
| `'default'` | 9.522 | 8.865 | – |
| `'trial_and_lock'` | 7.437 | 7.776 | 0 de 1.240 y 0 de 970 |
| `'rule'` | 6.271 | 6.945 | 0 de 390 y 0 de 328 |

Son los de la especificación, con diferencia 0 en todos los timesteps y salidas. En Londres con la norma 5, el primer
arreglo pasa de 1.845 horas ocupadas de frío a 2,5.

**También**: la comprobación 2 de `verify_accim_simulation()` sigue los dos modos; el módulo paramétrico tiene
`mixed_mode_control` (0, 1 y 2); la interfaz, su lista, que activa los campos de cada modo; y
`tools/mixed_mode_rules.py`, las reglas `accim_rule` y `accim_trial`. El modo mixto de las consignas basadas en el PMV no
cambia: su prueba sigue en la consigna de refrigeración, y queda como tarea compararla sobre el VST.

**Revisión independiente** (`notes/code-review-2026-12-22.md`, 7.26): cinco hallazgos, cuatro corregidos. El más serio: con
la consigna de ventilación por encima de la de refrigeración (`cooling_setpoint_maximum`), la prueba abría las ventanas
por encima de esta última. El quinto queda documentado: la regla es para un `min_opening_factor` de 0,25 o más. El año
de Sevilla conserva sus cifras.

**Verificación.** 2.638 pruebas pasan y 6 se omiten en el núcleo; 918 pasan en el módulo paramétrico; sin EnergyPlus,
2.624 pasan y 264 se omiten. La documentación se genera con los 52 avisos de siempre.

## 118. Las ventanas se abren lo que la zona necesita (`ventilation_control=4`)

> Las cifras de `'rule'` con el control 0 son de antes de la sección 119, que las cambia poco, y `'trial_and_lock'` ya no
> existe. Todas son de antes de los tamaños de la sección 128, con los que la electricidad baja (en Sevilla, con ocupación
> permanente y `'default'`, de 9.355 a 6.917 kWh): las de ahora están en la sección 4.2.8.2 de la guía. Desde la sección
> 137, el control 4 es el valor por defecto del modo mixto.

Pedido por el autor el 28 de diciembre, al ver que en días frescos la ventilación enfriaba las zonas de más: «¿habría
forma de automatizar el % de apertura de la ventana para evitar ese exceso de frío?».

**Qué es.** Un control de ventilación más, el 4, para el modo mixto (`hvac_mode` 2) con `mixed_mode_control` `'default'` o
`'rule'`. Su consigna de ventilación (VST) es la de los controles 0 y 2. La apertura ya no es del 100 % ni depende de la
diferencia de temperaturas: en cada timestep es la que mantiene la zona en su VST. No tiene parámetros. Con
`'trial_and_lock'` es un `ValueError`, porque la prueba se hace justo en el VST.

**Dónde está.** En el EMS: programas Erl dentro del IDF (`accim/sim/ems/auto_opening.py`, nuevo), que EnergyPlus ejecuta en
cada zona y timestep. No hace falta Python durante la simulación. `SetAutoOpening_<zona>` calcula la apertura, y
`ApplyAutoOpening_<zona>` (`'default'`) o `ApplyWindowRule_<zona>` (`'rule'`) decide si se abre y la aplica.

**Cómo se calcula.** La apertura es el calor que hay que sacar de la zona dividido entre el que sacarían las ventanas
abiertas del todo:

1. *Aire deseado* = 2 × VST − temperatura radiante: con el aire a esa temperatura, la operativa es el VST.
2. *Calor que hay que sacar* (W) = lo que el aire recibe de personas, equipos, luces, superficies, otras zonas y
   ventiladores (el balance de calor del aire que da EnergyPlus), más 4,5 W por m³ y por cada grado que falta para llegar
   al aire deseado, menos lo que ya se lleva la infiltración.
3. *Calor con la ventana abierta del todo* (W) = caudal × (aire deseado − exterior). El caudal se mide en cada timestep con
   las ventanas abiertas un 1 % o más, con lo que el aire exterior se llevó en el anterior: así incluye el viento, el efecto
   chimenea y el tamaño de las ventanas.
4. *Apertura* = 2 / 3, entre 0 y 1.

En el modelo de ejemplo en Sevilla (`'rule'`, ocupación permanente), el 10 de abril a las 08:10: hay que sacar 2.137 W y
las ventanas abiertas del todo sacarían 14.754 W, así que se abren un 14,5 %, y la zona queda a 24,60 °C (VST de 24,55). A
las 03:10, 367 / 18.145 W = 2,0 %.

**Con las ventanas cerradas** no hay caudal que medir, y el último sirve de poco a las pocas horas, porque cambia con el
viento. Por eso cada zona recuerda dos: el mayor de los últimos días, con el que cuenta el primer timestep de una apertura
(así abre de menos y no de más, y en el siguiente ya lo ha medido), y el que cabe esperar, con el que `'rule'` decide si
merece la pena abrir (el último durante tres horas y después un tercio del mayor). Con ellas abiertas nunca cuenta con menos
de una décima parte del mayor: en una calma se abrirían del todo. Hasta la primera apertura se suponen 40 renovaciones por
hora, y el triple para abrir.

**Cuándo se abren.** Con la zona por encima del VST y si hace falta al menos un 0,3 %; se cierran por debajo del 0,1 %. Al
llegar al VST ya no se cierran: se quedan con la apertura que mantiene la zona ahí. (Con un 1 % como mínimo, que fue lo
primero que se probó, en los mediodías de invierno de Chicago no se abrían, porque con el aire exterior a unos 0 °C basta un
0,5-1 %, y el aire acondicionado enfriaba 41 horas al año con frío fuera.) Las demás condiciones son las del modo.
Con `'rule'` salen del mismo balance, que también dice a qué temperatura quedaría la zona.

**Cuándo se cierran por calor con `'rule'`** (cambiado el 29 de diciembre). El primer timestep de una apertura abre las ventanas
un tercio de lo que hace falta, así que una zona que la batería tenía en su consigna de refrigeración se calienta un poco por
encima antes de empezar a bajar. Hasta ese día eso cerraba las ventanas: la batería trabajaba un timestep y volvían a abrirse.
Con las consignas adaptativas casi no pasaba, porque la de ventilación está a 2,9 K o más de la de refrigeración, pero sí con
consignas a 2 K una de otra (las estáticas de la categoría I de EN 16798-1 y de la A de ISO 7730), y en las oficinas también con
las estáticas de la categoría II, por las mañanas, cuando la zona está por encima de la consigna al llegar sus ocupantes. Ahora
solo cuenta la temperatura que se espera con las ventanas abiertas. Para que esa previsión valga también en una calma, tiene en cuenta que
entonces se abren solo una parte (cuatro líneas, `AutoCalm`): si siguen sacando menos calor del que hace falta, la previsión
llega en unos timesteps a la temperatura que tiene la zona, y se cierran.

Un año del modelo de ejemplo, de antes a ahora (aperturas de las dos zonas y, entre paréntesis, las de un solo timestep):

| Consignas y ocupación | Clima | Aperturas (de un timestep) | Electricidad (kWh) | Horas a más de 0,2 K por encima |
| :--- | :--- | :--- | :--- | :--- |
| EN 16798-1, categoría I, estáticas; permanente | Sevilla | 877 (129) → 744 (1) | 11.171 → 11.140 | 17 → 1 |
| | Londres | 724 (41) → 691 (8) | 4.337 → 4.329 | 3 → 0 |
| | Chicago | 793 (104) → 697 (8) | 8.612 → 8.592 | 15 → 1 |
| | Tampa | 715 (44) → 699 (24) | 12.957 → 12.956 | 1 → 0 |
| Las mismas, con el horario de una oficina | Sevilla | 911 (469) → 480 (16) | 8.071 → 7.947 | 43 → 1 |
| | Londres | 1.220 (745) → 484 (1) | 3.586 → 3.401 | 81 → 0 |
| | Chicago | 954 (477) → 492 (6) | 6.028 → 5.913 | 42 → 0 |
| | Tampa | 474 (65) → 427 (13) | 9.453 → 9.442 | 1 → 0 |
| Categoría II, estáticas, con el horario de una oficina | Sevilla | 662 (186) → 491 (14) | 7.756 → 7.709 | 14 → 1 |
| | Londres | 650 (175) → 478 (1) | 3.156 → 3.103 | 13 → 0 |
| | Chicago | 661 (174) → 495 (9) | 5.539 → 5.496 | 5 → 0 |
| | Tampa | 449 (33) → 436 (18) | 9.249 → 9.246 | 0 → 0 |
| ISO 7730, categoría A, estáticas; permanente | Sevilla | 1.533 (732) → 785 (4) | 12.093 → 11.931 | 116 → 4 |
| | Londres | 986 (263) → 724 (5) | 4.669 → 4.618 | 52 → 1 |
| | Chicago | 2.180 (1.483) → 724 (5) | 9.296 → 9.061 | 215 → 4 |
| | Tampa | 940 (237) → 735 (30) | 14.445 → 14.406 | 34 → 2 |

Con la categoría II adaptativa, la electricidad no cambia (menos de un 0,05 %). En la casa de ejemplo hay menos aperturas (de 2.579 a
2.294, y las de un timestep, de 1.093 a 755) con la misma electricidad, pero las zonas no se mantienen mejor: allí las ventanas dan
menos aire del esperado. Está en `automatic_rule_lines()` (`accim/sim/ems/window_rule.py`) y en la comprobación 2.

**Resultados**, un año del modelo de ejemplo con ocupación permanente (EN 16798-1, categoría II), del control 0 al 4:

| Clima | Modo | Electricidad (kWh) | Aperturas de las dos zonas |
|---|---|---|---|
| Sevilla | `'default'` | 10.549 → 8.041 | 10.970 → 712 |
| | `'rule'` | 7.725 → 7.549 | 2.351 → 741 |
| Londres | `'default'` | 7.361 → 3.128 | 9.403 → 607 |
| | `'rule'` | 3.753 → 2.985 | 1.072 → 627 |
| Chicago | `'default'` | 9.079 → 5.977 | 8.916 → 614 |
| | `'rule'` | 5.848 → 5.401 | 2.041 → 643 |
| Tampa | `'default'` | 10.764 → 9.657 | 9.303 → 624 |
| | `'rule'` | 7.677 → 7.641 | 3.883 → 759 |

Con `'rule'`, el aire acondicionado no enfría ni una hora con menos de 18 °C fuera (con el control 0, entre 142 y 837 horas
al año en cada zona). Con las ventanas abiertas en parte, las zonas están a 0,04-0,07 K del VST de media, y con ellas
abiertas, como mucho 0,8 K por debajo. Con las consignas SET (norma 24) en Sevilla, las horas por debajo de 18 °C pasan de 445 a ninguna.

**También**: lo tienen `AddAccis`, `modify_accis`, `zone_arguments`, las preguntas de la consola, el módulo paramétrico y la
interfaz; la comprobación 2 de `verify_accim_simulation()` vuelve a calcular la apertura (`Check2_AutomaticOpening`). Los IDF
sin el control 4 ni `'rule'` no cambian ni un byte. Un control de ventilación que no existe es ahora un `ValueError`, y el
módulo paramétrico descarta la ventilación natural (`hvac_mode` 1) con los controles 2 a 4: EnergyPlus se paraba con ambos.

**Y un arreglo de `'rule'`**: con lo que se subió el 27 de diciembre, EnergyPlus 26.1 se paraba si una zona estaba ocupada a
medianoche («'OPTNEXT' … has not been initialized»), porque simula unos timesteps antes del primer día, cuando los programas
de la regla aún no tenían sus valores iniciales. Ahora se los dan ellos mismos: cuatro líneas más en los IDF con `'rule'`, con
los mismos resultados. Lo encontró la revisión independiente (7.27 de `notes/code-review-2026-12-22.md`).

## 119. El modo mixto tiene dos modos, y otras decisiones del autor del 28 de diciembre

El autor respondió ese día a las preguntas que quedaban abiertas (`notes/decisions.md`, la primera entrada de ese día).
Esto es lo que cambia en el código.

**1. `'trial_and_lock'` desaparece**, con sus cinco argumentos `changeover_...` y el módulo `accim/sim/ems/changeover.py`.
`mixed_mode_control` tiene dos valores: `'default'` y `'rule'`. Ninguna versión publicada tuvo el tercero. Un modelo que lo
tenga es un `ValueError` que dice qué usar.

**2. `'rule'` compara temperaturas del mismo momento.** Las ventanas se cerraban en cuanto el aire exterior de ahora llegaba
a la temperatura que tenía el aire de la zona al acabar el paso anterior, que con las ventanas abiertas es casi la misma, y
volvían a abrirse antes de una hora. Ahora, con las ventanas abiertas, se compara con el aire exterior de ese mismo paso
anterior. En un año de Sevilla con ocupación permanente y control de ventilación 0, las aperturas de menos de una hora
después de cerrar pasan de 126 y 361 a 0 y 1.

| Ocupación permanente, control 0 | Electricidad (kWh) | Aperturas de las dos zonas |
|---|---|---|
| Sevilla | 7.725 → 7.693 | 2.351 → 1.872 |
| Londres | 3.753 → 3.753 | 1.072 → 1.008 |
| Chicago | 5.848 → 5.809 | 2.041 → 1.262 |
| Tampa | 7.677 → 7.634 | 3.883 → 2.620 |

En seis climas con horario de oficina, 24 de los 3.566 cambios de la batería a las ventanas pasan la consigna de
refrigeración, 0,39 K como mucho y durante uno o dos pasos de diez minutos (antes, 7 de 3.975 y 0,27 K).

**3. La consigna de ventilación (VST) de las consignas estáticas** (`comfort_mode` 0, con los controles 0, 2 y 4) es el
punto medio de las dos consignas. Antes era la temperatura de confort del modelo adaptativo, que no tiene que ver con ellas:
en Sevilla estaba por encima de la consigna de refrigeración el 38 % del año con EN 16798-1 (categoría II) y el 20 % con
ASHRAE 55 (80 %), y entonces no se abría ninguna ventana. Con `'rule'`, la electricidad pasa de 13.437 a 11.770 kWh y de
11.303 a 10.153 kWh; con `'default'`, cambia un 1 %.

**4. Las consignas estáticas de BRA Rupp** (normas 15 y 16) son las del artículo de accim de 2024 (su tabla 4), que son las
que tenía accim hasta la 0.7.7:

| Categoría | Invierno, refrigeración y calefacción (°C) | Verano (°C) |
|---|---|---|
| 80 | 23,5 y 21 | 25,5 y 22,5 |
| 90 | 23 y 21,5 | 25 y 23 |

En `comfort_mode` 0 eran 25 y 20 °C desde la versión 0.8.0. Y en `comfort_mode` 1, la categoría 90 tenía 23 °C en las dos
consignas por debajo del límite inferior, así que con la tolerancia se cruzaban.

**5. El modo mixto de las consignas basadas en el PMV** (`apply_apmv_setpoints()`, `apply_epmv_setpoints()` y
`apply_pmv_setpoints()` con `mixed_mode=True`) tiene `mixed_mode_control`, con `'default'` y `'rule'`, y pierde su relevo.
Como la regla compara temperaturas y estas consignas son valores de un índice, el EMS las convierte en temperaturas
operativas en cada timestep, con lo que el índice crece por cada kelvin según el termostato de la zona. Con −0,5 y 0,5, las
consignas distan solo 2-3 K entre sí y los dos modos abren poco las ventanas. `'rule'` evita casi todas las horas por debajo
de la consigna de calefacción que deja `'default'` (en Londres, de 280 a unas 10 en cada zona), pero en los climas fríos no
llega a abrirlas y gasta hasta un 17 % más. Con −0,7 y 0,7 las abre 457 y 465 horas al año en Sevilla, con un 5 % menos de
electricidad que `'default'`. La sección 4.8.3 de la documentación tiene nueve climas.

**6. Los sistemas VRF en modelos que ya tienen climatización** (`accim/sim/hvac/zone_systems.py`, nuevo). Si sus zonas
están servidas por circuitos de aire o de agua, `vrf_ac`, `vrf_mm` y `add_vrf_system()` se paran antes de cambiar nada, con un
mensaje que los nombra; `AddAccis` deja fuera ese modelo con un aviso. Si solo hay equipos de zona, se quitan enteros, con
sus ventiladores, baterías y cajas de mezcla; antes quedaban restos, y EnergyPlus daba de 3 a 25 errores graves. Los
circuitos del agua caliente sanitaria se conservan. De los 94 ejemplos de EnergyPlus 25.1 que se probaron, 51 se rechazan,
33 terminan sin errores graves y los otros diez son casos aparte: tres cuyos objetos propios nombran lo que se quita (accim
avisa), cinco que tampoco terminan sin accim, uno que eppy no puede escribir y uno cuyo precalentamiento no converge.

**7. La tabla completa de consignas** de la documentación (`full_setpoint_table.html`) se comparó con el código en todas las
normas, categorías y modos, y se corrigieron 33 filas (una de BRA Rupp y las demás de MEX Oropeza). La imagen
`full_table.png` se ha vuelto a generar a partir de ese archivo. La hoja de cálculo del autor necesita los mismos cambios.

**Pruebas nuevas**: `test_zone_systems.py` y `test_setpoints_of_every_standard.py`, que comprueba en todas las normas,
categorías y modos que las consignas no se cruzan y que son las de la tabla. Cambian 29 de los 40 archivos de la
referencia, comprobados línea a línea, y se quitan los dos del relevo.

**Verificación.** Las pruebas completas, en una copia congelada con este código: sin EnergyPlus, 2.650 superadas y 262
omitidas; las mismas con él instalado, 2.908 y 4; y las que simulan con él, 686 y 2. Ninguna falla. La documentación compila
con sus 52 avisos de siempre.

## 120. Lo que encontró la revisión de los cambios del 28 de diciembre

Una revisión independiente del punto 119, terminada el 29 de diciembre, encontró cinco defectos. Los cinco se han
reproducido y corregido, con pruebas (`notes/code-review-2026-12-22.md`, 7.28).

**1. Sistemas VRF en modelos con equipos de zona: lo que controlaba los nodos que desaparecen.** Si un gestor de consigna
(`SetpointManager:*`) o de disponibilidad (`AvailabilityManager:*`) actuaba sobre un nodo del equipo que se quita,
EnergyPlus se paraba, y accim no decía nada. Ahora se quitan con el equipo si todos sus nodos han desaparecido. Lo que
nombre alguno de esos nodos y se quede en el modelo, como un sensor del EMS propio, sale en el aviso.

**2. Extractores de zona en modelos con AirflowNetwork.** Si un `Fan:ZoneExhaust` es también un componente del
AirflowNetwork, EnergyPlus terminaba sin ningún mensaje. Ahora el modelo se rechaza antes de tocarlo, como los que tienen
circuitos de aire o de agua.

**3. Los modelos con el relevo de la versión de desarrollo se rechazan en todas partes.** `add_accis_to_idf()` y
`modify_accis()` ya los rechazaban; los parámetros del módulo paramétrico los cambiaban a medias, y
`verify_accim_simulation()` daba 45 discrepancias falsas. Ninguna versión publicada tuvo ese modo.

**4. Lo mismo con los modelos de consignas basadas en el PMV** que tienen el relevo que esas consignas tuvieron del 24 al 28
de diciembre.

**5. Las salidas de `'rule'` y del control de ventilación 4 se piden solo en cada timestep**, también si se llama a las
funciones por segunda vez con otras frecuencias. Sus medias horarias no significan nada.

Al corregir el primero apareció otro: el nodo de aire exterior de lo que se queda en el modelo (un calentador de agua en el
exterior, por ejemplo) se quitaba si estaba en un `OutdoorAir:NodeList`, y EnergyPlus daba dos errores graves. Corregido.

**Una segunda revisión independiente**, la de estas correcciones y las del punto 121, encontró otros quince defectos antes de
subirlas. Los quince se han corregido, con pruebas (`notes/code-review-2026-12-22.md`, 7.29). Los que más importan:

- Los modelos de DesignBuilder llaman a sus listas de nodos igual que accim (`<zona> Air Inlet Node List`). Si un gestor de
  consigna usaba una de ellas, el modelo acababa con dos listas del mismo nombre y EnergyPlus se paraba.
- El nodo de aire exterior que solo lee un sensor del EMS se quitaba, y EnergyPlus se paraba. También el de una unidad
  exterior de accim a la que el usuario hubiera puesto otro nodo, al llamar a accim por segunda vez.
- Quedaban funciones que aceptaban los modelos con el relevo de la versión de desarrollo: varios parámetros de los estudios,
  las consignas de los *hooks*, `add_vrf_system()` y `AddAccis` con `setpoint_type='pmv'`.

**Una pregunta para el autor**, que no es de estos cambios sino de siempre: en las zonas cuya climatización solo calienta
(radiadores, por ejemplo), el modo mixto cierra las ventanas por encima de la consigna de refrigeración y deja la zona a un
sistema que no puede enfriarla. En dos semanas de mayo en Sevilla, las dos zonas del modelo de prueba con radiadores
eléctricos llegan a 51,4 y 47,9 °C; con las ventanas abiertas (`hvac_mode` 1), a 43,1 y 41,4 °C. (La contestó el 29 de
diciembre: sección 124.)

**Verificación.** Las pruebas completas, en una copia congelada con este código: sin EnergyPlus, 2.675 superadas y 265
omitidas; las mismas con él instalado, 2.936 y 4; y las que simulan con él, 713 y 3. Ninguna falla. La documentación compila
con sus 52 avisos de siempre.

## 121. Dos cosas que decían EnergyPlus o eppy, y que ahora dice o resuelve accim

Era una tarea pendiente de `TODO.md`, del 28 de diciembre.

**1. Los argumentos que son un número se comprueban** en `AddAccis`, `add_accis_to_idf()`, `modify_accis()`,
`add_vrf_system()` y `print_setpoint_ems_code()`, antes de escribir ningún archivo o cambiar un modelo. Una lista
(`min_opening_factor=[0]`), `None` o un texto que no es un número dan un error con el nombre del argumento, y con el de la
zona si están en `zone_arguments`; antes accim los escribía tal cual y EnergyPlus se paraba. El texto de un número (`'0.5'`)
vale como el número. Además:

- En modo mixto se comprueba el factor de apertura de las ventanas, con las reglas que ya aplicaban las preguntas de la
  consola: `opening_factor_max_temp_diff` mayor que `opening_factor_min_temp_diff` y `min_opening_factor` entre 0 y 1. Con el
  mismo valor en las dos diferencias, el EMS dividía entre cero y EnergyPlus se paraba, fuera cual fuera el control de
  ventilación. Se comprueba con los valores que tendría cada zona: los suyos de `zone_arguments`, los de la llamada y, en
  `modify_accis()`, los que conserva.
- `setpoint_accuracy` tiene que ser mayor que 0, como decía el manual: con 0, EnergyPlus también se paraba. Los estudios
  paramétricos descartan ahora esa combinación.

**2. Los modelos con un objeto que tiene más valores que campos el IDD**, como una `Table:Lookup` de 2.700 valores. eppy 0.6 se
paraba al escribirlos (*list index out of range*, sin decir en qué objeto), porque busca las unidades de esos valores en el
IDD, que se acaba antes. Pasaba con `run_ep()`, con `add_accis_to_idf()` al guardar el modelo y con las funciones de
`accim.utils`, que leen el modelo una sola vez; `AddAccis` lo lee dos, y a la segunda eppy ya conoce esos campos. Ahora accim
los escribe enteros. Con el ejemplo `LookupTables.idf` de EnergyPlus 25.1, los resultados del archivo guardado son los del
original.

**Verificación.** Las pruebas nuevas fallan con el código anterior. Las pruebas completas son las del punto 120.

## 122. Las medias móviles de la tabla completa de consignas, y las normas leídas en sus artículos

**1. La tabla de la documentación** (`full_setpoint_table.html` y su imagen) decía otra media móvil que la del código en cuatro
normas, 36 filas. En IND IMAC R 7DRM y 30DRM (9 y 10) estaban cambiadas entre sí, como en accim hasta la versión 1.1.0; en IND
Dhaka y AUS Williamson (11 y 13) decía RMOT, y accim usa PMOT. La prueba que compara la tabla con el código no lo veía, porque
daba el mismo valor a las tres medias; ahora da uno distinto a cada una. El código no cambia.

**2. Las normas 2, 3, 6 y 9 a 20 se leyeron en sus textos** (`notes/comfort-standards-check-2026-12-22.md`), y se cierra
casi todo lo que quedó sin verificar el 22 de diciembre. Las rectas coinciden, y casi todas las bandas y los límites. Lo que
más pesa de lo que no coincide es la temperatura exterior: siete normas (JPN Rijal, CHN Yang, las dos australianas, las dos
brasileñas y la chilena) usan en accim la media de los 30 días anteriores, y en su artículo, una que da más peso a los
últimos días. No se cambió nada entonces, porque cambia sus resultados: el autor lo decidió ese mismo día (sección 123).

## 123. Las normas de confort, con la temperatura exterior, los límites y las horas de sus artículos

El autor aceptó lo propuesto para las diferencias entre las normas de accim y sus fuentes. **Cambia los resultados de 3 a 8,
13 a 16, 18, 20 y 21**, cuyas consignas serán otras que las de accim 1.1.0. Cuánto cambian en un año de tres climas está en la
sección 4.2 de la documentación detallada, y lo que tenía y tiene cada norma, en `notes/comfort-standards-check-2026-12-22.md`.

**1. La media de la temperatura exterior.** Todas las citadas aquí usaban la media de los 30 días anteriores de ASHRAE 55 (PMOT).

| Normas | Ahora |
| :--- | :--- |
| JPN Rijal (3) | media exponencial con α = 0,8: la RMOT de EnergyPlus o, si se da el archivo climático (`epw`), la que calcula el EMS |
| CHN GBT50785 (4 y 5), CHN Yang (6) y CHL Perez-Fargallo (21) | media ponderada de los 7 días anteriores |
| AUS Williamson (13) | media exponencial con α = 0,65 |
| AUS DeDear (14), BRA Rupp NV y AC (15 y 16) | media exponencial con α = 0,6 |

EnergyPlus no calcula esas medias, así que lo hace el EMS, como ya hacía con IND IMAC R 7DRM (9). Conviene dar el archivo
climático (`epw`) a `AddAccis` y a `modify_accis`: sin él, la media empieza con la de 30 días, y accim avisa. El artículo de 14
no da su α: el autor decidió que sea 0,6 (punto 128).

**2. CHN GBT50785 Cold y HotMild (4 y 5).** De 18 a 28 °C (categoría I) y de 16 a 30 °C (categoría II) son en la norma
temperaturas interiores, y accim las comparaba con la exterior, de modo que las consignas se salían de la norma: en Sevilla,
la de refrigeración de 4 en categoría I iba de 25,9 a 33,6 °C. Ahora las dos consignas se quedan dentro de esas temperaturas,
con 2 K al menos entre ellas, sea cual sea la temperatura exterior. Por eso, con frío, la consigna de refrigeración es de 20 °C
(I) o de 18 °C (II): es el límite superior que da la norma para los edificios sin calefacción ni refrigeración en uso, y una zona
con sol o cargas internas puede pedir refrigeración en invierno. La documentación lo advierte.

**3. Límites, horas y categorías.** El modelo adaptativo de CHL Perez-Fargallo (21) se aplica hasta 12 °C, y no hasta 20 °C: con
calor sus consignas bajan hasta 5,4 K. El verano de MEX Oropeza DryTropic y HumTropic (18 y 20) empieza en 22 °C (era 23) y
llega a 40 °C (era 45). La consigna estática de calefacción de AUS Williamson y DeDear (13 y 14) es la del día hasta medianoche, y
no hasta mediodía. Las de IND IMAC C NV y MM (7 y 8) con categoría 85, en el modo de confort 2, son las de la tabla de la
documentación, entre las de 80 y 90.

**4. IND Dhaka (11) tiene el modo de confort 0**, con las consignas estáticas del código indio, que la tabla ya le daba.

**5. Los modelos de accim 1.0 y 1.1 no cambian.** `modify_accis` conserva el código de sus normas, y con él sus resultados,
salvo que una zona pase a una norma cuyo código no tiene el modelo: entonces se escribe el de todas con esta versión, y un
aviso dice a qué normas les cambian las consignas.

## 124. Las zonas que su climatización no puede enfriar, en modo mixto (`ex_mm`)

Era la pregunta para el autor del punto 120, y aceptó la opción a. En las zonas cuyos equipos solo calientan (radiadores,
convectores, aerotermos...) o que no tienen ninguno, las ventanas se abren también por encima de la consigna de
refrigeración, y siguen abiertas, mientras el aire exterior esté más fresco que la zona. Y solo la calefacción cuenta como
climatización encendida, no la refrigeración que pide el termostato y que nadie da. Vale para `'default'` y `'rule'` y para
todos los controles de ventilación. Lo demás sigue igual: ocupación, viento, temperatura exterior mínima, consigna de
ventilación, días de diseño con las ventanas cerradas y, en `'rule'`, la condición de que la zona no se quede fría.

**Resultados.** Un año del modelo de prueba con radiadores eléctricos (EN 16798-1, categoría II), antes → ahora, en sus dos
zonas. Las horas son las ocupadas (3.120 por zona) con más de 1 K por encima de la consigna de refrigeración:

| Clima | `mixed_mode_control` | Control | Horas, zona 1 | Horas, zona 2 | Máxima (°C) |
|---|---|---|---|---|---|
| Sevilla | `'default'` | 0 | 2.791 → 2.065 | 2.820 → 2.005 | 59,8 → 50,0 |
| | `'default'` | 4 | 2.722 → 2.072 | 2.834 → 2.004 | 59,8 → 50,0 |
| | `'rule'` | 0 | 3.006 → 2.260 | 3.037 → 2.268 | 59,8 → 50,0 |
| | `'rule'` | 4 | 2.626 → 2.072 | 2.678 → 2.004 | 59,8 → 50,0 |
| San Francisco | `'default'` | 0 | 2.260 → 1.180 | 2.589 → 606 | 46,5 → 35,4 |
| | `'rule'` | 4 | 2.186 → 1.192 | 2.419 → 607 | 46,5 → 35,4 |
| Chicago | `'default'` | 0 | 1.593 → 1.146 | 1.595 → 1.120 | 52,1 → 41,8 |
| | `'rule'` | 4 | 1.500 → 1.149 | 1.452 → 1.121 | 52,1 → 41,8 |

Las horas que quedan son aquellas en que las ventanas abiertas no bastan para sacar todo el calor de estas zonas. En ese año
las ventanas apenas las enfrían de más: las horas a más de 0,5 K por debajo de la consigna de calefacción son las mismas con
el control 4, y con el 0 suben como mucho en 2 (Chicago, con un 1,1 % más de calefacción). Con el control 1 no es así: abre
desde la consigna de calefacción, como en todas las zonas, y en primavera las enfría. Suben en 10 en el año (Chicago, con un
2,2 % más de calefacción), y en dos semanas de abril, de 0,3 a 6,0 horas en una zona y de 0,3 a 0,8 en la otra, de 120.

**Qué zonas son.** Lo dice una función nueva, `accim.sim.hvac.existing.zones_without_cooling()`, a partir de las listas de
equipos del modelo. Solo cuenta lo que con seguridad no puede enfriar; todo lo demás, y lo que accim no conoce, se trata
como siempre. Una zona con el equipo de cargas ideales de apoyo (`existing_hvac_ideal_loads_backup=True`) sí puede
enfriarse. También la que algo enfría sin estar en su lista: un objeto `HVACTemplate` (salvo el de solo radiadores,
`BaseboardHeat`, sin aire exterior tratado), una torre de enfriamiento evaporativo, un tubo enterrado, el plénum de un
climatizador, un grupo de losas ventiladas o un sistema radiante de otra zona que enfría alguna de sus superficies. Y la que
tiene termostato pero no equipos: EnergyPlus se para con ella, así que sus equipos llegan después. La lista de lo que puede
enfriar así sale de los ficheros IDD de EnergyPlus, no de memoria, y una prueba avisa si una versión nueva trae otro objeto.

**Qué cambia en los modelos.** Solo los programas del EMS de esas zonas. Los modelos cuyas zonas pueden enfriarse todas, y
los de `vrf_mm`, salen idénticos: de los 40 archivos de la referencia cambia uno, el de los radiadores
(`b08_ex_mm_radiators`). Los modelos hechos antes conservan sus programas, también si se cambian con `modify_accis()` o con el
módulo paramétrico, y pasan la comprobación 2 como están, con una nota en el resumen que dice qué zonas tienen programas que
no son los de sus equipos. Para tener los nuevos hay que generar los IDF otra vez, o añadir el ACCIS de nuevo.

**Las consignas basadas en el PMV** (`mixed_mode=True`) tenían el mismo problema y tienen la misma solución. En Sevilla, con
−0,7 y 0,7 y `'default'`, las horas ocupadas con el PMV por encima de 1 bajan de 2.996 y 3.023 a 2.660 y 2.686. Estas zonas
pueden estar a 40 o 50 °C, muy lejos de sus consignas, y eso pedía dos cosas más en sus programas. La fórmula del aPMV cambia
de signo con un PMV por encima de −1/λ (3,4 en la temporada de calefacción, con el λ por defecto; unos 35 °C en el modelo de
prueba): una zona muy caliente tenía el índice de una muy fría, y sus ventanas seguían cerradas. El programa lo lee ahora con
el signo contrario; la salida `aPMV_<zona>` sigue dando lo que da la fórmula. Y con `'rule'`, la consigna de calefacción como
temperatura operativa es la del termostato, porque la recta que usan las demás zonas no vale tan lejos de las consignas. Con
el aPMV y sus consignas por defecto, en un año en Sevilla, las ventanas de las dos zonas pasan de estar abiertas 27 y 32
horas ocupadas a 3.067 y 3.089 con `'default'`, y de ninguna a 2.391 y 2.387 con `'rule'`. En las zonas que sí se enfrían no
cambia nada.

**Lo que queda.** Con `'rule'` y los controles 0 a 3, las ventanas siguen cerradas algunas horas ocupadas en que estas zonas
pasan de la consigna de refrigeración y hace frío fuera (con el 0 y el 2, de 110 a 263 al año, según el clima): es la
condición 4 de la regla, que no mira cuánto aire necesita la zona. Y con los controles 0 y 1, `'default'` abre y cierra las
ventanas muchas veces cuando hace frío, como en las demás zonas. Con el control 4 no pasa ninguna de las dos cosas.

**La comprobación 2 con `'rule'`.** De paso se corrigió un fallo anterior a este cambio, en todas las zonas y también con las
consignas basadas en el PMV: con los controles 0 a 3, una zona cuyas ventanas no se abrían nunca pasaba la comprobación
aunque su regla decidiera abrirlas, porque hasta la primera apertura no se miraban los pasos que dependen de lo que la regla
midió en los días de calentamiento. Ahora se comparan con la decisión que da el propio EMS (`Window Decision_<zona>`).

**Verificación.** Un año del modelo de prueba en tres climas, con cada modo y control, antes y después: 48 simulaciones, sin
errores graves. La comprobación 2, sin diferencias en 84 simulaciones de cuatro semanas con los programas nuevos ni en las
mismas 84 con los de antes. Con la apertura automática (`ventilation_control=4`) y el aPMV, un año en Sevilla: las ventanas
están abiertas en todas las horas por encima de la consigna de refrigeración con el aire exterior más fresco, y la máxima
baja a 50,0 °C. De los archivos de la referencia solo
cambia `b08_ex_mm_radiators`. Las pruebas nuevas son 45. Una revisión independiente encontró, antes de integrarlo, seis
puntos, ya corregidos; el más importante, que las zonas con objetos `HVACTemplate` se tomaban por zonas sin equipos.

## 125. Las revisiones en paralelo: lo que nadie había leído del paquete

El registro de la revisión del 22 de diciembre dice qué partes de accim no se habían leído. Se repartieron entre varios agentes,
cada uno en su copia y con experimentos, y todos sus cambios se leyeron antes de juntarlos. Los hallazgos están en
`notes/code-review-2026-12-22.md` (7.30 a 7.37), y lo que cambia para quien usa accim, en `CHANGELOG.md`. Lo que más importa:

**1. Figuras y números que estaban mal sin avisar.** Si se han hecho con una versión anterior, hay que repetirlos (la guía de
migración los lista):

- **Tablas horarias del módulo paramétrico** (`get_hourly_df()`, y las diarias, mensuales y del periodo, que salen de ellas): cada
  fila del CSV se tomaba por una hora. Con salidas por timestep, cuatro días de enero llegaban hasta el 22 de febrero y la
  electricidad del 30 de enero era de 4,2 MJ en vez de 178. Ahora se suman o se promedian los timesteps de cada hora, y si no hay
  salidas horarias ni por timestep, es un error.
- **Figuras e indicadores horarios**: la energía de las salidas en W, 1000 veces mayor (`compute_hourly_indicators()`); la energía
  por m² de todos los edificios con la superficie del primero; paneles de una misma fila con escalas distintas y sin números
  (`plot_hourly_period()`); los grados-hora multiplicados por 100 (`plot_comfort_screening()`); y las series por archivo climático,
  colocadas por posición, de modo que un periodo de julio recibía las de enero.
- **Figuras de los resultados**: `plot_categorical_boxplots()` dividía todo entre 3,6e6 y lo rotulaba en kWh; en varias, un mismo
  grupo cambiaba de color de un panel a otro.
- **`Table`**: el panel de «Seville» tenía también los puntos de «Seville_2050»; `scatter_plot()` dibujaba como ceros los valores que
  faltaban; y las salidas sin unidades (apertura de las ventanas, ocupantes) se sumaban en el tiempo en vez de promediarse.

**2. Estudios paramétricos.** `set_parameters()` comprueba los parámetros antes de simular. El ejemplo de la documentación,
`{'comfort_standard': [1, 2]}`, paraba EnergyPlus, porque la categoría de los modelos predefinidos (1) no existe en ASHRAE 55:
hay que dar también `category`. Otros cambios: las filas que se descartaban como repetidas sin que ninguna otra las repitiera,
`normalize_outputs()`, que dividía temperaturas y horas entre la superficie, los conglomerados y las comparaciones entre
estudios. **Ojo**: los argumentos que un estudio no varía tienen los valores de `add_accis_to_idf()` (tolerancia de 0,25 K, 7 K de
temperatura exterior mínima y 6 m/s de viento), no los de `AddAccis()`. (El autor los unificó el mismo día: sección 133.)

**3. La interfaz gráfica.** Una zona con el modelo personalizado (99) en la tabla de zonas, si ninguna norma marcada era la 99, no
recibía los coeficientes: sus consignas eran 0 °C. Las comas decimales (`0,5`) se leían como dos números, y ahora se rechazan con
un mensaje. Y se comprueban antes de empezar cosas que `AddAccis` rechazaba después de preparar los modelos.

**4. Errores nuevos donde antes accim callaba.** `name_suffix` con caracteres que un archivo no puede tener; valores imposibles de
los ocupantes en `set_pmv_input_parameters()`; `setpoint_accuracy` por encima de diez millones; la categoría 0 y los límites
negativos del aire exterior (sección 4.2 de la documentación); una versión de `run_ep()` que no es la del modelo; y el modelo de
ropa dinámica de ASHRAE 55 en zonas con termostatos de confort (Fanger), con el que EnergyPlus se paraba: allí hay que darlo como
función de la temperatura exterior de las 6:00. El modelo personalizado sin pendiente ni ordenada es un aviso.

**5. La documentación detallada** se leyó entera por primera vez frase a frase contra el código: 56 correcciones. Las que más
podían confundir: con ventilación natural y `ventilation_control=1`, las ventanas se abren por encima del límite superior de
confort, sea cual sea la consigna de ventilación; la temperatura exterior mínima y la velocidad máxima del viento actúan también
con ventilación natural; fuera de los límites de aplicabilidad, solo el modo de confort 2 usa consignas basadas en el PMV; y el
ejemplo de una función de Python durante la simulación cambiaba una variable que ningún termostato sigue. Una prueba compara
desde ahora las tablas y los ejemplos con el código.

**6. Las normas del mismo día (sección 123)** tuvieron su revisión independiente, con diez hallazgos corregidos. El que más pesa: al
dimensionar los sistemas, las medias móviles de EnergyPlus son 0 °C, así que las normas 4 y 5 salían con sistemas un 30-54 %
mayores de lo necesario; ahora, la media que calcula el EMS es allí la del día de diseño. (La sección 128 lo cambió después: con
los VRF de accim y una diferencia de temperaturas, así es con todas las normas, y con los demás sistemas la media sigue en 0 °C.)

Lo que cambiaría resultados sin ser un error claro no se ha tocado: está en `TODO.md`, para que el autor lo decida.

## 126. La apertura automática de las ventanas con las consignas basadas en el PMV (`ventilation_control=4`)

Estaba en `TODO.md` como decisión del autor. Es una opción: sin ella, los modelos no cambian.

**Qué es.** El modo mixto de `apply_apmv_setpoints()`, `apply_epmv_setpoints()` y `apply_pmv_setpoints()`
(`mixed_mode=True`) abría las ventanas según la diferencia entre la temperatura interior y la exterior, un 25 % como mínimo.
El argumento nuevo `ventilation_control`, por zona como los demás, tiene dos de los códigos del ACCIS: 2, el de siempre (el
valor por defecto hasta la sección 129), y 4, la apertura automática de la sección 118: en cada timestep, el EMS calcula la que mantiene la zona en
su consigna de ventilación (neutral, por defecto). Funciona con `'default'` y con `'rule'`, con AirflowNetwork y con objetos de
ventilación natural, con los VRF de accim y con los sistemas del modelo, y en las zonas que nada refrigera.

**Por qué hacía falta.** Con −0,5 y 0,5, las consignas de un índice distan solo 2-3 K entre sí. Con una apertura del 25 % o
más, `'default'` enfriaba las zonas por debajo de la consigna de calefacción, y `'rule'` casi nunca abría las ventanas.

**Resultados**, un año del modelo de ejemplo con el aPMV entre −0,5 y 0,5. Electricidad del sistema (kWh) y horas ocupadas por
debajo del límite de calefacción en cada zona, del control 2 al 4:

| | `'default'` (kWh) | Horas por debajo | `'rule'` (kWh) | Horas por debajo |
| :--- | :--- | :--- | :--- | :--- |
| Sevilla | 9.556 → 7.656 | 55 y 84 → 0 | 9.609 → 6.762 | 0 → 0 |
| Aberdeen | 4.378 → 2.811 | 373 y 361 → 22 y 20 | 5.132 → 2.632 | 19 y 17 → 22 y 20 |
| Londres | 4.974 → 3.105 | 281 y 280 → 14 y 11 | 5.649 → 2.595 | 11 y 9 → 14 y 11 |
| Chicago | 6.895 → 5.655 | 196 y 217 → 33 y 27 | 7.248 → 4.759 | 31 y 26 → 33 y 27 |
| Golden (Colorado) | 7.614 → 5.517 | 194 y 217 → 12 y 10 | 8.137 → 4.440 | 12 y 10 → 12 y 11 |
| Washington | 6.709 → 5.246 | 211 y 219 → 10 y 8 | 6.997 → 4.511 | 8 y 7 → 10 y 8 |
| San Francisco | 6.292 → 2.553 | 165 y 224 → 0 | 7.130 → 1.936 | 0 → 0 |
| Shimla | 6.800 → 4.629 | 107 y 117 → 2 y 2 | 7.314 → 3.689 | 2 y 2 → 2 y 2 |
| Sídney | 8.313 → 6.552 | 84 y 105 → 0 | 8.200 → 4.948 | 0 → 0 |

Con −0,7 y 0,7 en Sevilla, 8.802 → 7.010 kWh con `'default'` y 8.325 → 6.221 kWh con `'rule'`. Con las ventanas abiertas en
parte, las zonas están a 0,06-0,11 K de su consigna de ventilación de media, y nunca por debajo de la de calefacción. En otros
modelos, un año en Sevilla: con equipos autónomos (PTAC), 8.155 → 6.321 y 8.276 → 5.606 kWh; en una casa cuyas ventanas son
objetos de ventilación natural, 13.503 → 13.156 y 14.435 → 12.931.

**Límites.** El EMS lee el índice del timestep anterior, así que un cambio de actividad puede coger a la zona con las ventanas
abiertas: en esa casa, cuyos ocupantes se acuestan a las 22:00, las horas por debajo del límite de calefacción pasan de 34 y 34 a
47 y 47 con `'rule'`, y de 38 y 36 a 40 y 40 con `'default'`. Con EnergyPlus 9.4, el PMV que lee el EMS va un timestep por detrás
de las temperaturas, y las ventanas enfrían de más: hasta 0,7 del aPMV por debajo de la consigna de ventilación, frente a 0,2
con 9.6, 25.1, 26.1 y 26.2.

**Cómo está hecho.** Las líneas del EMS son las del ACCIS: `opening_lines()` (`accim/sim/ems/auto_opening.py`) y
`automatic_rule_lines()` (`accim/sim/ems/window_rule.py`) las escriben para los dos, y las del ACCIS no cambian. La consigna de
ventilación del índice se convierte en temperatura operativa en el mismo sitio que las de la regla (`_temperature_lines()` de
`accim/sim/pmv_mixed_mode.py`).

**En qué se aparta del ACCIS.** Con `'rule'`, cuando las ventanas llevan abiertas media hora, también las cierra la temperatura
que tiene la zona, si está en su consigna de refrigeración; en el ACCIS solo cuenta la que se espera con ellas abiertas (sección
118). Durante la primera media hora no cuenta: el primer timestep las abre un tercio de lo que hace falta, y una
zona en su consigna de refrigeración está aquí a 1 K de la de ventilación, así que se calentaba por encima de la primera, las
ventanas se cerraban, la batería trabajaba un timestep y volvían a abrirse. En un año de Sevilla, las aperturas de un solo
timestep pasan de 728 de 1.192 a 45 de 571, y la electricidad de 6.910 a 6.762 kWh.

**También**: la comprobación 2 de `verify_accim_simulation()` vuelve a calcular la apertura (`Check2_AutomaticOpening`); el
módulo paramétrico tiene `pmv_ventilation_control` (2 y 4), y la interfaz, un campo; y las salidas nuevas
(`Automatic Opening Factor_<zona>`...) son solo por timestep.

## 127. Los modelos con objetos del EMS que se llaman como los de accim

accim añade al modelo programas del EMS cuyas variables, sensores y actuadores tienen nombres fijos (`OutT`, `DesignDay`,
`ComfStand`, `m`, `n`...). EnergyPlus no admite dos con el mismo nombre, así que, si el modelo ya tenía uno, accim no añadía el
suyo y los dos lo compartían, sin avisar. Medido con EnergyPlus 25.1 en el modelo de ejemplo de dos zonas, del 1 al 3 de julio en
Sevilla:

| El modelo tiene | Qué pasaba |
| :--- | :--- |
| un sensor `DesignDay` que vale 1 | las ventanas del modo mixto no se abrían |
| un programa con un contador `n` | el contador daba 18,7 de media en vez de 72,5 |
| un programa que da un valor a `OutT` | la consigna de refrigeración, con la media `rmot_alpha`, bajaba 2,6 °C |
| un programa `SetAST` | EnergyPlus se paraba |

**1. Ahora ese modelo se rechaza antes de tocarlo**, con un mensaje que nombra los objetos y pide darles otro nombre. Lo hacen
`add_accis_to_idf()`, `modify_accis()`, las funciones de las consignas basadas en el PMV y las de los hooks, y
`set_parameters()` en el módulo paramétrico, con un `ValueError`; `AddAccis` deja fuera ese IDF, con un aviso, y sigue con los
demás. Está en la sección 4.1.6 de la documentación detallada.

**2. Solo se rechaza lo que puede cambiar resultados.** No se rechazan un sensor igual que el de accim, ni las variables a las que
un programa del modelo da siempre un valor antes de leerlas (`m` y `n` en tres ejemplos de EnergyPlus: solo cambian dos salidas de
prueba de accim, `z_test_CustAST_m` y `z_test_CustAST_n`, en uno de ellos), ni los modelos que ya ha preparado accim, a los que se
les puede volver a aplicar. De los 52 archivos de ejemplo de EnergyPlus 25.1 con objetos del EMS, no se rechaza ninguno.

**3. Los nombres no están en una lista.** accim ejecuta primero la llamada en una copia del modelo sin sus objetos del EMS y
compara lo que ha escrito en ella (`accim/sim/ems/own_names.py`), así que valen también los nombres que tenga en el futuro. Los
modelos sin EMS propio no se copian, y ningún IDF de salida cambia.

## 128. El tamaño de los sistemas de climatización, el modo de confort 1 y otras respuestas del autor

El 29 de diciembre por la tarde el autor respondió «sí a todo» a las preguntas que habían dejado las revisiones de ese
día. **Cambia los resultados de casi todos los modelos**, sobre todo por el primer punto.

**1. EnergyPlus dimensiona los VRF de accim con la temperatura exterior del día de diseño**, si se pide
`supply_air_temp_input_method='temperature difference'`. Las consignas adaptativas dependen de la media de la
temperatura exterior de los días anteriores. EnergyPlus la calcula durante el año, pero no mientras dimensiona los
sistemas, donde vale 0 °C. Así que los sistemas se dimensionaban con las consignas del tiempo más frío, y salían grandes
para refrigerar. Ocurría desde las primeras versiones de accim. Ahora un programa nuevo del EMS, `SetDesignDayMean`
(`accim/sim/ems/design_day_mean.py`), le da la media del propio día de diseño, que es la que tendría si ese día se
repitiera. Al empezar el año deja de actuar, así que las consignas del año son las mismas.

| Modelo de prueba, ASHRAE 55 (80 %), Sevilla | Antes | Ahora |
| :--- | :--- | :--- |
| Cargas de refrigeración de diseño de las dos zonas | 4.444 y 3.444 W | 3.722 y 2.839 W |
| Electricidad del año, solo aire acondicionado | 9.363 kWh | 8.170 kWh (−13 %) |
| Electricidad del año, modo mixto | 9.546 kWh | 8.504 kWh (−11 %) |

En ninguno de los dos casos hay horas ocupadas a más de 0,5 K por encima de la consigna de refrigeración. No cambian los
modelos con las potencias fijadas por el usuario ni los de consignas que no dependen de la temperatura exterior: las
estáticas, menos las de las normas 7 a 11, 15 y 16, que siguen la media exterior o tienen estaciones. Los modelos hechos
con accim 1.0 y 1.1 conservan su tamaño con `modify_accis`.

**Los demás sistemas conservan el tamaño de accim 1.1.0**, el de una media de 0 °C (segunda respuesta del autor, el
30 de diciembre): los que ya tiene el modelo (`'ex_ac'` y `'ex_mm'`) y los VRF de accim con `'supply air temperature'`. Su
caudal es la carga dividida entre la consigna menos la temperatura de impulsión, así que con la media del día de diseño
perderían mucha más capacidad. Con los equipos autónomos del modelo de prueba en Sevilla, las horas ocupadas a más de
0,5 K por encima de la consigna, de 6.240, pasarían de 0 a 33 con `ex_ac` y de 15 a 704 con `ex_mm`. Se midió en la
revisión de la sección 134, cuando el autor ya había aceptado el cambio con las cifras de los VRF, y se le volvió a
preguntar.

**2. El modo de confort 1 de EN 16798-1 y ASHRAE 55 (1 y 2), fuera de los límites, de 7 a 15 h.** Sus consignas son
entonces las del CTE, que en esas horas no refrigera (50 °C). La consigna de ventilación era la mitad entre 20 y 50 °C,
es decir, 35 °C, y ni el aire acondicionado ni las ventanas enfriaban la zona por debajo. Ahora es de 22,5 °C, como en
ESP CTE (0). En enero y febrero en Sevilla, con la zona siempre ocupada, las dos zonas pasaban 77 y 66 horas por encima
de 27 °C en los 23 días fuera de los límites, con 33,4 °C de máxima; ahora, ninguna, y 25,3 °C. La electricidad de los
dos meses pasa de 1.151 a 1.220 kWh con el control de ventilación 0, que abre las ventanas del todo, y de 589 a 325 con
el 4. Con `mixed_mode_control='rule'` y el control 0 no se arregla del todo (47 y 39 horas en lugar de 90 y 80): la
regla deja cerradas las ventanas si, con todo su aire del exterior, la zona quedaría demasiado fría.

**3. AUS DeDear (14) usa α = 0,6** en la media de la temperatura exterior, como BRA Rupp (15 y 16), del mismo
laboratorio. Su artículo no da los pesos; 0,6 es el valor que mejor reproduce su figura 12. Respecto a los de EN 15251,
que tuvo unas horas ese día, sus consignas cambian 0,08 K de media en un año en Sevilla (0,34 como mucho), 0,10 (0,90)
en Chicago y 0,07 (0,31) en San Francisco. Respecto a accim 1.1.0, 0,43 K de media en Sevilla (1,55), 0,42 en Chicago
(3,93) y 0,25 en San Francisco (1,06).

**4. Las demás respuestas** están en las secciones siguientes: la apertura automática por defecto en el modo mixto de
las consignas basadas en el PMV (129), las tablas y las figuras de `Table` (130), las cosas pequeñas (131), los
resultados y las figuras de los estudios paramétricos (132) y sus valores por defecto (133). La 134 es la revisión de
los puntos 1 y 2. En las zonas que nada enfría no cambia nada: la guía recomienda en ellas el control de ventilación 4
(sección 4.2.8.3).

## 129. La apertura automática, por defecto en el modo mixto de las consignas basadas en el PMV, y EnergyPlus 9.4

Dos cosas del mismo módulo, `accim/sim/pmv_mixed_mode.py`. La primera es la decisión del autor sobre lo que la sección
126 dejó en `TODO.md`; la segunda, una de las cosas pequeñas de las revisiones del mismo día.

**1. `ventilation_control=4` es el valor por defecto.** Con `mixed_mode=True`, `apply_apmv_setpoints()`,
`apply_epmv_setpoints()` y `apply_pmv_setpoints()` abren las ventanas de cada zona lo que necesita para quedarse en su
consigna de ventilación, y no según la diferencia entre la temperatura interior y la exterior. Los resultados son los de
la sección 126: en Sevilla, 7.656 kWh en lugar de 9.556 con `'default'`, y 6.762 en lugar de 9.609 con `'rule'`, sin
horas ocupadas por debajo del límite de calefacción. Con `ventilation_control=2` se tiene lo de antes. Lo que ha
cambiado con ello:

- **Los modelos ya escritos no cambian solos.** La línea del valor por defecto no se escribía, así que un modelo sin
  ella tenía 2. Ahora se escribe siempre (`set ventilation_control_<zona> = 4`, o 2), y un modelo sin ella sigue siendo
  2 para todo lo que la lee (los programas, el módulo paramétrico, la comprobación 2 de `verify_accim_simulation()`),
  también si después se cambia otra de sus entradas. Solo pasa a 4 si se vuelven a pedir las consignas, o
  `add_mixed_mode()`, con `mixed_mode=True`.
- **Sin `mixed_mode=True`**, el error es ahora para `ventilation_control=2`, que es el que no es por defecto (con la
  comprobación de antes habría fallado cualquier llamada sin modo mixto).
- **Los tres argumentos del factor de apertura** (`opening_factor_max_temp_diff`, `opening_factor_min_temp_diff` y
  `min_opening_factor`) no hacen nada con la apertura automática. Quien los daba sin decir el control de ventilación se
  quedaría sin ellos y sin saberlo, así que hay un aviso que dice cuáles son, en qué zonas no se usan y cómo se usan. Un
  estudio paramétrico que los varía sin que ninguna zona los use avisa en `set_parameters()`, antes de simular.
- **En la interfaz**, esos tres campos solo se pueden rellenar con el control 2, y una sesión guardada antes se queda en
  2.

**2. Con EnergyPlus anterior a 9.6, el PMV va con la temperatura del aire del timestep anterior.** La sección 126 decía
que con 9.4 el PMV que lee el EMS va un timestep por detrás de las temperaturas. Es más concreto: su temperatura
radiante es la de su timestep, y la del aire, la del anterior, exactamente (diferencia de 0,0000 K; comprobado con 8.9,
9.0 y 9.4, y no pasa con 9.6, 25.1 y 26.2). El EMS convertía las consignas del índice en temperaturas partiendo de la
temperatura operativa de la zona, que no es la de ese PMV: las ventanas abrían de más y de menos por turnos. Ahora parte
de la que la zona tiene con el aire de ese PMV (`mm_index_t_<zona>`, y la salida `Operative Temperature of the
Index_<zona>`). Del 1 al 14 de abril en Sevilla, con el modelo de ejemplo y la apertura automática, la distancia media
del aPMV a la consigna de ventilación con las ventanas abiertas en parte, y el valor más bajo con las ventanas abiertas:

| | `'rule'`: media en cada zona | El más bajo | `'default'`: media en cada zona | El más bajo |
| :--- | :--- | :--- | :--- | :--- |
| EnergyPlus 9.4, antes | 0,083 y 0,066 | −1,19 | 0,073 y 0,070 | −0,35 |
| EnergyPlus 9.4, ahora | 0,056 y 0,042 | −0,57 | 0,054 y 0,041 | −0,21 |
| EnergyPlus 25.1 | 0,036 y 0,028 | −0,19 | 0,036 y 0,029 | −0,19 |

Lo que queda de diferencia es de la temperatura radiante media, con la que la apertura automática calcula la temperatura
del aire que la zona necesita: al empezar un timestep, el EMS de 9.4 lee la del timestep anterior, y desde 9.6, la del
que empieza. Con la del timestep anterior, EnergyPlus 25.1 da 0,054 y 0,040 con `'rule'`, y 0,054 y 0,042 con
`'default'`. Le pasa lo mismo a la apertura automática de los ACCIS: en el mismo modelo mantiene las zonas, de media, a
0,15 y 0,11 K de su consigna de ventilación con 9.4, y a 0,10 y 0,08 K con 25.1. No se ha tocado: en el punto en que
corren estos programas, el EMS de 9.4 no tiene la del timestep que empieza. El −0,57 es un solo caso, el 8 de abril a
las 6:20: los ocupantes llegan a una zona que está a 30 °C, y desde un aPMV de 2,3 la línea recta pone su consigna de
ventilación en 24,2 °C en lugar de 26,3. La electricidad es casi la misma con las dos versiones: 88,2 kWh (9.4) y 88,5
(25.1) con `'rule'`, y 126,8 y 127,4 con `'default'`.

**Por qué así.** `TODO.md` proponía usar la temperatura operativa del timestep anterior: se queda a 0,04 K de la exacta,
necesita guardar un valor y sería un error en un modelo que se actualice a otra versión. Las líneas nuevas se escriben
según la versión del modelo (`Version`), pero son correctas en todas, porque comparan la temperatura del aire del PMV
con la de la zona: donde es la misma, no cambian nada. Un IDF de 9.4 actualizado a 25.1 sigue bien (0 diferencias en la
comprobación 2, y las dos temperaturas iguales salvo en el primer timestep). Los modelos de 9.6 en adelante no cambian.

## 130. Los ocupantes de cada zona, las tablas de `Table` y los textos de las figuras

Son los puntos sobre `Table`, las figuras horarias y una salida del EMS que la revisión del 29 de diciembre dejó para el
autor (sección 125), que los aceptó ese mismo día.

**1. `People Occupant Count_<zona>` son los ocupantes de la zona, con cualquier frecuencia.** El ACCIS declaraba esta
salida como suma (`Summed`), y EnergyPlus sumaba sus timesteps. Ahora es una media (`Averaged`). Medido con EnergyPlus
25.1 en el modelo de ejemplo, con 6 timesteps por hora, del 2 al 9 de mayo; valor máximo de una zona:

| Frecuencia | Antes | Ahora | *Zone People Occupant Count* |
| :--- | :--- | :--- | :--- |
| Timestep | 4,018 | 4,018 | 4,018 |
| Hora | 24,110 | 4,018 | 4,018 |
| Día | 216,994 | 1,507 | 1,507 |
| Mes y periodo de simulación | 1.301,96 | 1,130 | 1,130 |

Cambia ese campo en los IDF de salida (936 salidas en 36 de las 41 configuraciones de los archivos golden) y nada más:
las consignas, los contadores de horas y `verify_accim_simulation()` leen el valor de cada timestep, que era correcto.
**Ojo**: los CSV de los modelos de versiones anteriores tienen la suma. `Table`, que solo toma esta salida con
`standard_outputs=False`, los divide desde el 31 de diciembre si su IDF está al lado (sección 141). Ninguna otra salida del
ACCIS tiene el problema.

Las tablas de los estudios paramétricos también la promedian. Sumaban las salidas del ACCIS sin unidades que no
conocían, lo que coincidía con EnergyPlus mientras era una suma; ahora un día tendría 36,17 ocupantes en vez de 1,507.

**2. Lo que no se simuló no tiene valor en `wrangled_table(reshaping='pivot')`.** Tenía un 0, y por tanto un ahorro del
100 % en las comparaciones. Ahora no tiene valor (NaN; en Excel, una celda vacía), como con `'unstack'`. Tampoco se
comparan los totales de dos simulaciones con meses distintos: a una sin febrero le salía por eso un ahorro del 60 %.

**3. Un nombre mal escrito en un orden ya no pasa inadvertido.** En `custom_cols_order` y `custom_rows_order` de
`Table`, en `custom_order()` y en los `*_order` de las figuras horarias, dejaba fuera su categoría sin decir nada. Ahora
un aviso dice los nombres que los datos no tienen y las categorías que se quedan fuera, y un orden que no tiene ninguna
es un error. Además, las filas que `custom_order()` deja sin valor no salen en las tablas ni en las figuras: antes salía
una columna `nan`, o se paraban con un `TypeError`.

**4. Las salidas del gancho del PMV en `Table`.** `HookPMV_<zona>` y `HookPMVsaturated_<zona>` están entre las salidas
estándar, como las del ATHB y las del SET: `<zona>_Hook_PMV`, promediada, y `<zona>_Hook_saturated (h)`, sumada, con
valores de bloque y de edificio. Los nombres del EMS no servían, porque el segundo contiene el primero, y las figuras
toman las columnas cuyos nombres contienen el que se les da.

**5. El aspecto de las figuras.**

- Los nombres de los datos se escriben como son: matplotlib deja fuera de la leyenda los que empiezan por `_` y toma por
  fórmula el texto entre dos `$`. Lo que escribe el usuario (etiquetas, títulos nuevos) puede seguir teniendo fórmulas.
- Con dos o más ejes secundarios en las figuras de `Table`, cada uno va detrás de los números y del rótulo del anterior,
  con un solo rótulo por eje, y la figura se ensancha lo que ocupan. Antes, los números del segundo tapaban el rótulo
  del primero.
- El eje vertical tiene los nombres de todos sus datos, y no solo el primero. Sin `supxlabel`, el horizontal tiene el
  nombre de su columna, o el del caso de referencia; `supxlabel=''` no pone ninguno.
- En `plot_monthly_distributions()`, un rótulo más ancho que un panel se escribe una vez, y no en cada panel encima del
  siguiente.

**Verificación.** Cada punto tiene sus pruebas, que fallan con el código anterior, y las figuras se dibujaron y se
miraron antes y después. El módulo nuevo `accim/data/postprocessing/figure_texts.py` tiene las funciones de los textos.

## 131. Las cosas pequeñas que dejaron las revisiones del 29 de diciembre

Eran una entrada de `TODO.md`; el autor aceptó lo que se proponía en ella. Ninguna cambia un IDF de salida.

**1. Un modelo que accim no puede usar ya no para `AddAccis()` para los demás.** Si en la carpeta había un IDF sin
ocupantes, la llamada se paraba y no se generaba nada. Ahora se deja fuera, con un aviso que nombra el archivo y dice
por qué, y se generan los IDF de salida de los otros. Pasa lo mismo con los de una versión de EnergyPlus que accim no
admite, que no está instalada o que no es la de los demás, con los que tienen zonas o ventanas cuyos nombres no valen
para el EMS y con los que eppy no puede leer. Si no queda ninguno, un `ValueError` da los motivos de todos. Lo que pide
un argumento de la llamada y un modelo no puede tener sigue parándola antes de escribir ningún IDF (una zona de
`zone_arguments` que no está en ningún modelo, por ejemplo): eso es de la llamada, no del modelo.

**2. `run_ep()` avisa antes de simular si los nombres tienen acentos.** (Desde el 31 de diciembre `run_ep()` simula estos
archivos: sección 143.) Medido en Windows:

| | Nombre del IDF o del EPW con acentos | Carpeta con acentos |
| :--- | :--- | :--- |
| EnergyPlus 25.1, 25.2, 26.1 y 26.2 | todos los archivos de resultados salen con otro nombre (`Cádiz` pasa a `CÃ¡diz`) y no hay CSV | los nombres están bien, pero no hay CSV |
| EnergyPlus 9.4 y 9.6 | bien con los acentos del español; otros caracteres cambian (`Łódź` pasa a `Lódz`) o paran EnergyPlus | EnergyPlus se para |

EnergyPlus no lo dice: termina sin errores. El aviso nombra los archivos o la carpeta y llega antes de la pregunta de
`confirm`, con los dos backends; en la interfaz está en la pregunta que hace antes de simular. Las versiones de la 22.1
a la 24.2 no se han podido medir y se tratan como la 25.1. Además, `estimate_results_size(simulate=True)` simulaba en la
carpeta temporal del usuario: si el nombre del usuario tenía un acento, daba 0 MB para los CSV sin decir nada. Ahora
simula junto a los IDF.

**3. El tamaño que imprime `AddAccis()` cuenta todas las salidas.** No contaba las que se añaden según la norma y las
opciones de cada IDF de salida. Un año del modelo de ejemplo con salidas horarias:

| IDF de salida | Antes | Ahora |
| :--- | :--- | :--- |
| Norma 1 (EN 16798-1) | 30,2 MB | 30,2 MB |
| Norma 4 (media exterior que calcula el EMS) | 30,2 MB | 30,9 MB |
| Limitador de la deriva | 30,2 MB | 33,2 MB |
| Norma 24 (SET de Sun, 2026) | 30,2 MB y una nota | 39,1 MB |

Para saberlo, `AddAccis` hace en memoria un IDF de salida de cada clase (norma, modo HVAC y control de la ventilación) y
cuenta sus salidas: tarda entre 1,6 y 1,9 s más por cada IDF de entrada después del primero. Comparado con simulaciones
de enero (EnergyPlus 25.1), el número de valores es exacto en los 11 casos; el tamaño de los ESO y CSV se queda a menos
de un 7 % con salidas horarias, y entre un 8 y un 17 % por encima con salidas por timestep. Si los IDF de salida de un
modelo no tienen todos las mismas salidas, el mensaje tiene una línea por grupo, y la tabla `results_size`, una fila,
con el primer IDF de cada uno en la columna nueva `from_idf`.

**4. `accim.lists` avisa de que está obsoleto** (`DeprecationWarning`), como los demás nombres de accim 0.x: se usa
`accim.constants`. accim no lo usa por dentro.

**5. Los actuadores del EMS del modelo sobre lo que controla accim** (sección 127). accim solo miraba los nombres, y un
actuador del modelo con otro nombre puede actuar sobre la misma ventana o la misma consigna. Lo que hace EnergyPlus
(medido con 9.4, 9.6, 25.1, 25.2 y 26.2): cada componente toma el valor del último de sus actuadores en el IDF, sea cual
sea el orden de los programas. El aviso que había sobre las ventanas decía que contaba el último programa, y no era así.

| El modelo tiene un actuador de | Qué pasa | Qué hace accim ahora |
| :--- | :--- | :--- |
| la apertura de una ventana que abre accim | gana el de accim, que se añade al final | un aviso: el del modelo no hace nada |
| lo mismo, añadido a mano a un IDF de salida | gana el añadido, aunque ningún programa le dé valor | un aviso |
| la consigna de refrigeración de una zona (30 °C) | la zona sigue la del modelo: 31,2 °C de máxima del 1 al 3 de julio, en vez de 27,5 °C, aunque el horario de accim tiene sus valores | un aviso (antes, nada) |
| el caudal de un objeto de ventilación natural | la ventana ventila siempre lo que dice el modelo | un aviso (antes, nada) |

Es un aviso y no un error porque el modelo funciona, se sabe cuál de los dos cuenta, y un error rechazaría modelos como
el ejemplo de EnergyPlus que abre las ventanas según la humedad (`EMSAirflowNetworkOpeningControlByHumidity.idf`), que
tiene un actuador así.

También: un objeto con el nombre de una variable local de los programas de accim (`slope`...), añadido a mano a un
modelo que ya tiene el ACCIS, se rechaza como los de la sección 127 (un sensor `slope` de la velocidad del viento daba
−0,16 en vez de 2,7 m/s de media); y hay un aviso si el modelo declara variables globales con nombres de accim que
ninguno de sus objetos usa, porque un script de Python puede leerlas con la API de EnergyPlus. Lo que hay dentro de los
scripts no está en el IDF, así que accim no puede verlo; las `PythonPlugin:Variables` son otras variables, aunque se
llamen igual.

## 132. Los resultados y las figuras de un estudio paramétrico: lo que decidió el autor

La revisión del 29 de diciembre dejó para el autor lo que cambiaba tablas, nombres o figuras del módulo paramétrico
(`TODO.md`). El autor lo aceptó todo el mismo día.

**1. Tablas diarias, mensuales y del periodo sin salidas horarias.** `get_output_df()` solo leía salidas horarias; ahora
lee también las diarias, mensuales y del periodo de los archivos que no las tienen, en CSV y en ESO, con el mismo
resultado: comprobado con simulaciones de EnergyPlus 25.1 a cada frecuencia, la mayor diferencia relativa es de 2·10⁻¹³.
Un estudio al que le bastan los días puede escribir sus salidas con `output_frequencies=['daily']` (sus CSV ocupan unas
20 veces menos). En las medias, cada mes cuenta lo que duran sus días: del 28 de junio al 10 de agosto, 27,84 °C, y no
los 27,17 °C de la media de los tres meses. Una salida no se reparte: pedir días a un archivo de meses es un error que
dice qué hay que escribir.

**Ojo con los meses.** En un CSV que solo tiene salidas mensuales o del periodo, EnergyPlus pone el nombre del mes y
nada más, y ordena las filas por la fecha en que acaba cada periodo: el día de diseño del 15 de julio es una fila `
July` antes de la ` July` del periodo de simulación. Lo que las distingue es el archivo `.eio`. Si el modelo simula sus
días de diseño y ese archivo no se ha guardado, es un error que lo dice: contar esas filas como del periodo sumaría un 9
% a la electricidad de los 44 días de la prueba.

**2. La misma variable de varias zonas, leída sin `name`,** se llama con su zona (`Zone Operative
Temperature_BLOCK1:ZONE1`), y no `Zone Operative Temperature`, `Zone Operative Temperature_1`... En una optimización era
peor: las que no son objetivos se llamaban todas igual, y en los resultados solo quedaba la última zona, sin avisar.
Para seguir con un guion, unos resultados o un punto de control que tengan los nombres de antes, hay que darlos en la
columna `name`.

**3. Comparar dos estudios que no tienen ninguna salida en común** (`compare_with()`, `compare_simulation_instances()`)
ya no dice que son iguales: `equal` es `None`, que en un `if` no es verdadero.

**4. Las figuras.** Lo que cambia al repetirlas:

| Figura | Antes | Ahora |
| :--- | :--- | :--- |
| Mapa de calor y contornos con paneles | cada panel, con su escala de color | una escala para todos; `share_color_scale=False` da la de antes |
| Radar | una métrica sin valores era un 0, y una igual en todos los grupos, un 0,5 | se quedan fuera, con un mensaje; con menos de tres, un error |
| Frente de Pareto, soluciones de compromiso y coordenadas paralelas | las soluciones dominadas casi no se veían (contraste de 1,1 a 1) | grises, detrás del frente (3,3 a 1) |
| Soluciones de compromiso | si dos métodos elegían la misma solución, un marcador tapaba al otro | un marcador, con los dos nombres |
| Frente de Pareto con `color_by` | del rojo al verde, el mismo color para una persona daltónica | del morado al amarillo (viridis) |

**5. `normalize_outputs()`** pasa a kWh/m² también las columnas de energía sin unidad que están en minúsculas (`HVAC
energy`), con la misma regla que las figuras; y no divide entre 3,6e6 las que dicen otra unidad (`Heating_kWh`).

**6. `add_epw_suffix_category()`** entiende los nombres con su extensión (`Seville_tmy.epw`), que recibían la categoría
por defecto. La regla estaba escrita tres veces, y ahora, una.

**7. El resumen de un estudio (`simulation_summary`)** no se calculaba si un lector devolvía la serie de valores de una
salida, como en el ejemplo de varios modelos y archivos climáticos (`unhashable type: 'list'`). Ahora deja fuera esas
columnas.

## 133. Los estudios paramétricos: los valores por defecto de `AddAccis`, cada modelo una vez y los pares de límites

Tres cosas que la revisión del módulo paramétrico dejó al autor, aceptadas el 2026-12-29, y una más que salió al
hacerlas.

**1. Lo que un estudio no varía tiene ahora los valores por defecto de `AddAccis()`.** `ParametricSimulation` y
`OptimisationSimulation` preparan los modelos con `add_accis_to_idf()`, que tiene otros. Afecta a los modelos
predefinidos, al modelo personalizado y a las consignas de los hooks:

| Argumento | Antes | Ahora |
| :--- | :--- | :--- |
| tolerancia de las consignas (`setpoint_tolerance`) | 0,25 K | 0,1 K |
| diferencia con la temperatura exterior mínima para ventilar (`min_outdoor_temp_offset`) | 7 K | 50 K |
| velocidad máxima del viento para ventilar (`max_wind_speed`) | 6 m/s | 50 m/s |

**Cambia los resultados de los estudios que no los varían.** Un año en Sevilla, modelo de ejemplo de dos zonas,
EnergyPlus 25.1, electricidad de la climatización en kWh (con el código del 31 de diciembre):

| | Total | Calefacción | Refrigeración |
| :--- | ---: | ---: | ---: |
| modo mixto, antes | 10.167 | 58 | 8.560 |
| modo mixto, con los tres valores nuevos | 10.211 | 829 | 7.842 |
| modo mixto, ahora (con la apertura automática: apartado 137) | 7.405 | 41 | 5.824 |
| climatización completa (`vrf_ac`), antes | 11.164 | 1.744 | 7.871 |
| climatización completa (`vrf_ac`), ahora | 10.462 | 1.415 | 7.506 |

En modo mixto, con las ventanas abiertas del todo, el total casi no cambia, pero la calefacción pasa de 58 a 829 kWh: con
50 K y 50 m/s las ventanas se abren también con frío y con viento. Para tener los de antes, `modify_accis(building, setpoint_tolerance=0.25,
min_outdoor_temp_offset=7, max_wind_speed=6)` con cada modelo de `sim.buildings`, antes de simular. No cambian ni
`add_accis_to_idf()`, que conserva sus valores por defecto, ni los modelos que ya tenían el ACCIS cuando se crea el
estudio, que conservan lo que eligió el usuario.

**2. El plan completo simula cada modelo una sola vez.** Con `hvac_mode` 0 las ventanas están cerradas, así que los
argumentos de las ventanas no cambian nada, y `{'hvac_mode': [0, 2], 'mixed_mode_control': [0, 1]}` simulaba dos veces
el mismo modelo. Ahora queda una de las combinaciones repetidas, con las primeras opciones del plan, y el mensaje dice
cuántas se quitan y por qué: `with hvac_mode 0, mixed_mode_control changes nothing, so they repeat a model (1)`. La
tabla de lo que no cambia nada está en el paso 5 de la página del módulo. Además de las ventanas, tiene el limitador de
la deriva y, según la norma y el modo de confort, la categoría, sus desfases y las consignas estáticas (en el modo de
confort 0, por ejemplo, los desfases de la categoría no se usan). Se ha comprobado con EnergyPlus en dos modelos (con
ventilación calculada y con ventilación programada), y lo que depende de la norma, con el código EMS de todas ellas.
Antes se quitaban las filas de `hvac_mode` 0 con un control de la ventilación, un desfase o una velocidad del viento
distintos de 0, y un plan sin ningún 0 en esas opciones se quedaba sin climatización completa. Los planes propios
(`sampling_custom`) y los de rangos se simulan como están.

**3. Un par válido de límites funciona siempre.** Los parámetros se aplican uno detrás de otro, y el primero se
comparaba con el valor antiguo del segundo: un mínimo de 30 °C y un máximo de 32 °C daban un error en un modelo cuyo
máximo era 28 °C. Ahora cada simulación mira los pares cuando el modelo ya tiene todos los parámetros, en cualquier
orden, tanto en la simulación paramétrica como en la optimización. Un par que se cruza sigue siendo un `ValueError`, con
los dos valores y la zona, y EnergyPlus no llega a ejecutarse. Vale para los límites de las consignas y para las
consignas estáticas.

**4. Un estudio del modelo personalizado respeta los coeficientes del modelo.** Si el modelo ya tenía la norma 99 con
sus coeficientes (de `AddAccis` o de `modify_accis()`), los que el estudio no variaba se cambiaban por los de ASHRAE 55
con el 80 % de aceptabilidad. Ahora solo se rellenan los que faltan. `AccimPredefModelsParamSim` tampoco cambia ya los
argumentos de un modelo que tenía el ACCIS: antes le daba la norma 99 y los modos de su modelo base. Y en los estudios
de los modelos predefinidos, la norma 99 solo admite el modo de confort 3: con otro, EnergyPlus se paraba.

## 134. El tamaño de los sistemas y la consigna de ventilación del modo 1: lo que encontró la revisión

Un revisor que no había escrito los dos cambios (la media del día de diseño al dimensionar, y los 22,5 °C del modo 1 de
las normas 1 y 2 fuera de sus límites) los leyó e intentó romperlos. Los hallazgos están en
`notes/code-review-2026-12-22.md` (7.39).

**1. Los sistemas existentes perdían más de lo que decían sus cargas.** Es lo que más importaba: por esto, el autor
decidió el 30 de diciembre que conserven el tamaño de accim 1.1.0. En la primera versión del cambio, accim daba a EnergyPlus,
mientras dimensiona, las consignas de la media del día de diseño (29,8 °C en Chicago con ASHRAE 55, 80 %) en vez de las
de 0 °C (24,3 °C). Con los VRF de accim y la impulsión por diferencia de temperatura, el caudal sigue a la carga. Los
sistemas existentes suelen dar la temperatura de impulsión (14 °C), y entonces el caudal es la carga dividida entre la
consigna menos esos 14 °C: baja mucho más que la carga. Horas ocupadas de un año (de 6.240, sumadas las dos zonas) con
la temperatura operativa más de 0,5 K por encima de la consigna, en el modelo de ejemplo con equipos autónomos (PTAC):

| | Tamaño de 0 °C | Media del día de diseño | Consignas constantes de 20 y 26 °C |
| :--- | :--- | :--- | :--- |
| Aire acondicionado (`ex_ac`), Chicago | 0 | 40 | 8 |
| `ex_ac`, San Francisco | 0 | 10 | 0 |
| `ex_ac`, Sevilla | 0 | 33 | no medido |
| Modo mixto (`ex_mm`), Chicago | 20 | 462 | 237 |
| `ex_mm`, Sevilla | 15 | 704 | 592 |

El caudal bajaba un 44 % y la capacidad de las baterías, un 31 y un 37 %, con unas cargas solo un 14 % menores. Con la
media móvil del archivo climático en la fecha del día de diseño, en vez de la del propio día, serían 363 y 574 horas en
modo mixto: no lo resuelve. Los VRF de accim con `supply_air_temp_input_method='supply air temperature'` se comportaban
igual, y también conservan el tamaño anterior: en Chicago perdían la mitad de su capacidad y pasaban de 0 a 93 horas con
aire acondicionado y de 3 a 506 en modo mixto (20 con consignas constantes); en Sevilla, de 0 a 33 y de 17 a 842 (850
con consignas constantes).

**2. Con los VRF de accim** (diferencia de temperatura), los dos tamaños mantienen la consigna en Sevilla, San
Francisco, Chicago, Tampa y Golden, con entre un 10 y un 17 % menos de electricidad.

**3. Errores corregidos:** EnergyPlus 9.1 a 9.3 se paraba con todos los IDF de salida, porque el programa nuevo leía
`TimeStepNum`, que esas versiones no tienen; `add_accis_to_idf()` y `modify_accis()` escribían modelos con los que
EnergyPlus se paraba si se partía de un modelo de la rama sin ese programa; la comprobación de las consignas que se
cruzan usaba otro perfil diario; en los modelos de versiones anteriores, la consigna de ventilación del modelo
personalizado con una métrica exterior comparaba con los límites otra media; y, en un estudio con el parámetro
`comfort_standard` sobre uno de esos modelos, unas simulaciones se dimensionaban con el día de diseño y otras con 0 °C.

**4. La consigna de 22,5 °C del modo 1**: con `mixed_mode_control='rule'` y las ventanas abiertas del todo
(`ventilation_control=0`) quedan la mitad de las horas de calor, porque la regla no abre si todo el aire de fuera
enfriaría demasiado la zona; con la apertura automática (4), ninguna. En climas fríos, abrir del todo cuesta energía: en
Golden, 10.461 kWh al año en vez de 8.992; con la apertura automática, 5.162 en vez de 6.344.

**5. La documentación** decía que ESP CTE no refrigera de 7 a 15 h (son los modos 1 de las normas 1 y 2: ESP CTE tiene
25 °C desde las 8 h), y sus cifras eran de dos archivos climáticos de Sevilla distintos. La sección 4.2 tiene ahora con
qué media se dimensiona, desde cuándo y qué cambia en cinco climas; la guía de migración, un punto para cada cambio; y
la página de errores, el de las consignas que se cruzan.

## 135. Las tablas horarias de una simulación que cruza el fin de año, y los meses de los archivos sin horas

**1. Las fechas.** EnergyPlus escribe las filas de su CSV en el orden de sus fechas, no en el de la simulación: con un
periodo del 30 de octubre al 12 de febrero, enero está antes que octubre. `get_hourly_df()` ponía las fechas una detrás
de otra desde la primera fila, así que la tabla iba del 1 de enero al 16 de abril sin ningún aviso: los 63 días de
octubre a diciembre llevaban las fechas del 13 de febrero al 16 de abril. Pasaba lo mismo en las tablas diarias y
mensuales que se calculan a partir de ella, y en las de una optimización.

Ahora `_without_sizing_periods()` (`accim/parametric_and_optimisation/hourly.py`) ordena las filas como se simularon, con
`run_period_rows()`, que ya sabía hacerlo y no se usaba en este caso. Con esa misma simulación, hecha con EnergyPlus
25.1, la tabla va del 30 de octubre de 2023 al 12 de febrero de 2024 y sus 106 días coinciden con los del CSV. Los
totales del periodo eran correctos, y también las tablas hechas con salidas diarias o mensuales y las de los ESO.

Una revisión independiente encontró que las fechas también estaban mal, sin ningún aviso, en otros casos. Ya están
corregidos:

| Caso | Qué pasaba |
| :--- | :--- |
| Varios periodos de simulación en un modelo | Las horas iban una detrás de otra desde la primera fecha. Con un periodo del 1 al 7 de julio y otro del 20 de diciembre al 10 de enero, 528 de las 696 horas tenían otra fecha. Con `file_source='eso'` solo salía el último periodo |
| Un 29 de febrero en el segundo año (de diciembre a marzo) | Sus horas llevaban la fecha del 1 de marzo, y las siguientes iban un día tarde |
| Un estudio con simulaciones de un año bisiesto y de otro normal | Todas llevaban fechas de 2024 |
| Más de un año seguido | El CSV solo guarda la última vez que se simula cada fecha, y esas horas llevaban las fechas del primer año. Ahora llevan la suya, y un aviso dice que el resto está en el ESO |
| Los valores horarios de las celdas de los resultados (`return_time_series`) | Si el modelo simula sus días de diseño, sus horas van primero, y se tomaban por los primeros días del periodo |
| Los indicadores y las series por clima que las figuras leen de los archivos | Cada fila se tomaba por una hora desde el 1 de enero, también las de los días de diseño. La media móvil que los indicadores calculan con el archivo climático va ahora por la fecha de cada hora; con un periodo que no fuera un año entero, daban un error |
| La simulación de dimensionado de la climatización (`Do HVAC Sizing Simulation for Sizing Periods`), en un modelo que no simula sus periodos de dimensionado | Sus días de diseño, que el `.eio` no menciona, eran filas de la tabla (432 horas para 15 días de abril). Además, los avisos decían sin motivo que el `.eio` podía ser de otra simulación, porque EnergyPlus repite en él la lista de periodos |

**Lo que se hizo con esas tablas hay que repetirlo**, pero solo en estos casos y en los del punto 3. Las demás tablas de un
único periodo dentro de un año no cambian: las de los 135 resultados de los cuadernos son las mismas.

**2. Los meses, en los archivos que solo tienen salidas mensuales.** Eran errores de los lectores:

- `read_eso_using_readvarseso()` daba solo el último mes del ESO (agosto, de junio, julio y agosto), porque el CSV que
  escribe ReadVarsESO no dice de qué simulación es cada mes. Ahora se cuentan en el propio ESO.
- Con un día de diseño posterior al periodo y en su mismo mes (el 21 de julio, y un periodo del 1 al 7 de julio), los
  valores del mes eran los del día de diseño.
- Los periodos de dimensionado con días del archivo climático (`SizingPeriod:WeatherFileDays` y
  `SizingPeriod:WeatherFileConditionType`) se tomaban por periodos de simulación, también en las tablas horarias.
- `read_simulation_csv()`, con la que `Table` lee los CSV, dejaba los meses de los días de diseño como meses del periodo
  de simulación (7 filas para 3 meses), con una nota. EnergyPlus escribe una fila por cada día en que acaba un mes de
  una simulación o de un día de diseño, y ahora se leen así.

**3. Los CSV en los que EnergyPlus escribe un valor en la columna siguiente.** Es un error de EnergyPlus, medido en las
versiones 9.6 a 26.2 (la 9.4 no lo tiene). En las filas en las que solo tiene valor la primera salida del archivo, escribe
un campo vacío de más delante de él (` 07/01  01:00:00,,17.075`):

- En un archivo con una sola salida les pasa a todas las filas. La tabla de una salida horaria empezaba el 1 de enero y
  tenía los días de diseño, con el aviso de que no se podía leer la fecha; la de una salida diaria o mensual daba un error
  que decía que no tiene valores.
- En un archivo con salidas diarias y mensuales les pasa a casi todos los días: la salida mensual tenía los valores de
  la diaria, y la tabla diaria, 3 de 12 días, sin ningún aviso.

`read_energyplus_csv()` (`accim/data/postprocessing/simulation_csv.py`) lee el archivo como `pandas.read_csv()` y devuelve
cada valor a su columna. La usan `Table`, `read_csv_outputs()`, las tablas, las figuras y las copias filtradas del módulo
paramétrico, `hours_within_setpoints()` y los indicadores que calculan la SET. De qué salida es un valor lo dice la fecha de
su fila, porque cada salida tiene valor siempre que acaba un periodo de su frecuencia: el que está solo a las 08:00 es de la
salida horaria, y no de la de cada paso de los sistemas (`Each Call`) que tiene al lado, y el que está solo a la 01:00 no es
de una salida diaria. Los archivos que no tienen nada fuera de sitio, que son casi todos, se leen igual que antes.

**Las salidas con horario propio** (el campo `Schedule Name` de `Output:Variable`) tienen otro error de EnergyPlus, de las
versiones 9.4 a 26.2: si el horario deja valores fuera, escribe los demás en el CSV uno detrás de otro desde la primera
fila, con fechas que no son las suyas, y sin decir que tienen horario. Con un horario siempre encendido están bien. accim
no puede saber de qué fecha es cada uno, así que ahora avisa. En el ESO están bien: `get_hourly_df(file_source='eso')` da
cada valor con su fecha. (Desde la sección 145, accim los lee del ESO de la simulación, si está junto al CSV.)

**4. La comprobación.** Las tablas horarias, diarias y mensuales de 627 simulaciones, desde el CSV y desde el ESO, frente
a los registros de los ESO leídos sin accim: 3.144 tablas y ninguna mal. Son archivos de ejemplo de EnergyPlus 8.9, 9.4,
9.6, 25.2 y 26.2 elegidos al azar, con uno a tres periodos y salidas de todas las frecuencias. En la primera muestra, de
139 simulaciones, tenían alguna tabla mal 86 con el código de `80e920f8` y 13 con las primeras correcciones: así se
encontraron el punto 3 y los días de diseño que el `.eio` no menciona.

**5. Una prueba que fallaba con Python 3.9.** La comprobación de GitHub con Windows y Python 3.9 falló en el commit
`80e920f8` por una prueba nueva, no por accim: comparaba dos números exactos después de leer uno de un CSV, y pandas
2.3.3 (la última versión para Python 3.9) lee 25,351581293664342 como 25,351581293664346. Ahora los compara con la
tolerancia habitual.

## 136. Los cuadernos de ejemplo en modo mixto, con la apertura automática de las ventanas

Con `ventilation_control=0`, el valor por defecto que tenían, las ventanas del modo mixto se abren del todo aunque haga
frío, y la calefacción de los ejemplos era sobre todo la de las zonas que se acababan de enfriar. El autor aceptó el 30 de
diciembre que usen `ventilation_control=4`, con el que se abren solo lo que cada zona necesita.

| Cuaderno | Cambio |
| :--- | :--- |
| 02, 11 y `wf2` (módulo paramétrico) y el del registro de normas | `ventilation_control` 4, escrito en el cuaderno: tratan del modo mixto |
| 00, 01, 04 a 08 y 10 | El 4, que ya es el valor por defecto (apartado 137): su modelo personalizado está en modo mixto, y sus textos no lo decían |
| El caso del artículo, el ejemplo completo del webinar de la IBPSA y `using_addAccis` | No cambian: los dos primeros reproducen algo publicado, y el tercero explica el control 2 |
| 09 | Solo su página, ejecutada de nuevo: no simula, lee los resultados del 02 y del 07 |
| 03, `wf1`, `wf3`, `wf4` y `wf5` | No cambian: son de aire acondicionado |
| `using_morph_epws` | No cambia: solo ventilación natural, donde el control 4 no actúa |

Resultados de un año en Sevilla, con EnergyPlus 25.1:

| | Antes (control 0) | Ahora (control 4) |
| :--- | :--- | :--- |
| 11, consignas de SET de 21 a 25 °C: calefacción / refrigeración | 798 / 13.467 kWh | 147 / 13.525 kWh |
| 11, consignas de SET de 22 a 28 °C: calefacción / refrigeración | 612 / 9.414 kWh | 160 / 9.503 kWh |
| 02, EN 16798-1: calefacción, según la categoría y la ciudad (con Sídney) | 61 a 350 kWh | 0 a 45 kWh |
| `wf2`: casos en que el modo mixto gasta menos que el aire acondicionado | 36 de 40 | 40 de 40 |

**Lo que mejora es la calefacción; el total cambia poco**: en el 02, entre un 3,6 % menos y un 0,8 % más.

**Las caídas de 2 K o más que aún se ven en algunas horas del 11 no son un error de accim.** Cada apertura se calcula
con el aire que entró en el paso anterior. Si el viento cambia, entra demasiado aire hasta el paso siguiente, media hora
después. En el año hay 58 y 115 horas con esas caídas por debajo del VST, y en 45 y 96 la causa es el viento: venía por
detrás de la abertura (17 y 48), había calma (8 y 14) o arreció (20 y 34). Con 6 pasos por hora en vez de 2, quedan 2 y 10.

Con el viento por detrás, EnergyPlus no le da caudal a la abertura: nada a partir de 99° (versiones 25.1 a 26.2), aunque
su manual da otra ecuación, con la que siempre entraría algo. El cuaderno y la guía (sección 4.1.2) lo explican.

## 137. La apertura automática de las ventanas, por defecto en el modo mixto

**Decisión provisional**: el autor la dejó en manos de Claude Code el 31 de diciembre de 2026 («Haz lo que creas mejor»).
Si no la confirma, basta con volver a poner 0 en `DEFAULT_VENTILATION_CONTROLS` (`accim/sim/generation.py`).

Antes, `AddAccis()` pedía siempre `ventilation_control` en modo mixto, y los modelos de los estudios paramétricos tenían 0:
las ventanas se abren del todo, también en invierno, y la calefacción repone después el calor perdido. Con 4 se abren solo
lo que cada zona necesita para quedarse en su consigna de ventilación.

| Dónde | Antes | Ahora |
| :--- | :--- | :--- |
| `AddAccis()`, modo mixto | había que darlo | 4 si no se da |
| `AddAccis()`, ventilación natural | había que darlo | 0 si no se da (la apertura automática no existe en ella) |
| Los modelos que preparan los estudios y las optimizaciones | 0 | 4; con `hvac_mode` 1, 0 |
| `modify_accis()`, la primera vez después de `add_accis_to_idf()` | se quedaba en 0 | el valor por defecto del modo de cada zona |
| `modify_accis()`, después | se queda como está | igual, salvo si la llamada cambia el modo de una zona que tenía el valor por defecto del modo anterior: recibe el del nuevo, y un aviso dice qué zonas pasan de 0 a 4 |
| `add_accis_to_idf()` y los modelos hechos con versiones anteriores | 0 | igual: su estado inicial no cambia |

Los nombres de los IDF de salida llevan el valor: `VC_4` en lugar de `VC_0`.

**Resultados de un año**, con EnergyPlus 25.1 y el modelo de dos zonas (EN 16798-1, categoría III), en kWh de electricidad
del sistema de climatización, con el calor que dan las baterías a las zonas entre paréntesis (también en kWh):

| Ciudad | Solo aire acondicionado | Modo mixto, control 0 | Modo mixto, control 4 |
| :--- | ---: | ---: | ---: |
| Sevilla | 8.017 (0) | 5.145 (786) | 4.795 (0) |
| Sídney | 7.739 (0) | 3.620 (348) | 3.343 (0) |
| Ahmedabad | 9.662 (0) | 8.564 (49) | 8.511 (0) |
| Londres | 5.129 (107) | 3.574 (2.199) | 2.535 (126) |
| Aberdeen | 4.516 (240) | 3.474 (3.268) | 2.175 (250) |

Con las medias horarias, las horas ocupadas fuera de las consignas son las mismas con los tres (de 0 a 4 de las 3.132 de cada zona). Contadas por intervalos de cálculo, el control 0 deja más: 49 en Sevilla y 118 en Londres (la suma de las dos zonas), frente a 3 y 8 con el control 4.

El contador `Heating:Electricity` no sirve aquí para medir la calefacción: EnergyPlus cuenta en él el consumo de las unidades
interiores apagadas (20 W cada una) hasta que vuelven a refrigerar. En Sevilla, con el control 4, marca 55 kWh sin que las
baterías hayan dado calor.

**Dónde lo hace peor que el control 0.** El control 4 mantiene la zona en su consigna de ventilación y no la enfría por debajo, así que de noche acumula menos frío en los cerramientos. Se nota en tres casos (300 simulaciones de un año, 121 parejas de los dos controles):

- *Edificios pesados y ocupados día y noche, con `mixed_mode_control='rule'`.* El modelo de dos zonas con 20 cm de hormigón a la vista gasta 2.965 kWh en lugar de 2.565 en Sevilla, 2.999 en lugar de 2.697 en Madrid y 2.387 en lugar de 2.132 en Tampa, casi sin horas fuera de las consignas con ninguno de los dos (media hora en Madrid con el control 0). Con `ventilation_setpoint_offset=-2` gasta 2.393, 2.531 y 2.074, sin horas fuera.
- *Zonas que nada refrigera, en esos mismos edificios.* 1.009 horas por encima de la consigna de refrigeración en lugar de 551, en Sevilla; 389 con ese desplazamiento.
- *Con `min_outdoor_temp_offset=7` y `max_wind_speed=6`.* Hasta un 10 % más. El control 4 no necesita esos límites: conviene dejar los dos en 50, su valor por defecto.

En los demás casos gasta entre un 54 % menos y un 1 % más con `'default'`, y entre un 36 % menos y un 4 % más con `'rule'`.

**A quién le cambian los resultados**: a los estudios en modo mixto que no varían el control, y a los programas que llaman a
`add_accis_to_idf()` y a `modify_accis()` sin darlo. Para tener los de antes, `ventilation_control=0`.

**Dos avisos nuevos.**

- `opening_factor_max_temp_diff`, `opening_factor_min_temp_diff` y `min_opening_factor` solo sirven en ventilación natural
  y, en modo mixto, con los controles 2 y 3. Si se dan y ninguna ventana los usa, `AddAccis()`, `modify_accis()` y los
  estudios lo dicen. Antes no hacían nada y nadie avisaba.
- `AddAccis()` dice qué modos de climatización se quedan sin IDF de salida, si otros sí los tienen. Por ejemplo, la
  ventilación natural con `ventilation_control=[4]`, que solo admite 0 y 1. Antes se quedaban fuera sin decir nada.

**Las filas de una optimización**, en el orden de sus evaluaciones. Con varios procesos salían en el orden en que terminaba
cada proceso, distinto cada vez. Ahora la misma semilla (`random.seed()` antes de `run_optimisation()`) da la misma tabla.
Las soluciones eran las mismas que antes hasta la sección 138, con la que una semilla da otros candidatos.

**Para comparar el modo mixto con el aire acondicionado** hay que usar el modo 0 del mismo tipo (`vrf_mm`), y no `vrf_ac`:
`vrf_ac` mantiene las consignas también sin ocupantes, y los modos 0 y 2 de `vrf_mm` solo con ellos. En Sevilla, con la
categoría I y el modo de confort 2, son 10.462 kWh con `vrf_ac` y 10.171 con el modo 0 de `vrf_mm`. No es un cambio: ya era así, y la guía no lo
decía.

## 138. Las optimizaciones: los algoritmos, la reanudación y las carpetas

**Decisión provisional** de Claude Code, como la anterior. NSGA-II, el algoritmo por defecto, busca igual que antes.

Una revisión probó los 15 algoritmos de `run_optimisation()` con problemas de los que se conoce la solución. Tres no buscaban
como deben, porque besos da a todos el mismo cruce y platypus unos valores que aquí no sirven:

| Algoritmo | Qué pasaba | Ahora |
| :--- | :--- | :--- |
| `GDE3` | usaba el cruce de besos y no su evolución diferencial: con 500 evaluaciones, un frente peor que el de NSGA-II | usa la suya si todos los parámetros son rangos: un frente mejor que el de NSGA-II en los dos problemas de la literatura |
| `MOEAD` | comparaba los objetivos en sus unidades: con energía en J y horas de disconfort, solo contaba la energía | divide cada objetivo por su rango en el frente: da lo mismo con cualquier unidad. NSGA-II sigue siendo algo mejor |
| `CMAES` | sus primeros pasos eran de 0,5 en las unidades de cada parámetro: con una infiltración de 0 a 0,01 no terminaba, y con un rango de 50 solo miraba una parte | cada parámetro va de 0 a 1 |

Si el algoritmo no puede resolver el problema, el error sale antes de empezar: por ejemplo, objetivos que se maximizan con
`MOEAD`, o restricciones con `IBEA`. Antes, algunos paraban a la mitad y `CMAES` buscaba el mínimo de lo que había que maximizar.

**La semilla.** Con `random.seed()`, los candidatos eran otros según se guardasen o no las carpetas de las simulaciones, y con
varios procesos. Ahora son siempre los mismos. A cambio, una semilla de una versión anterior da otros candidatos.

**Reanudar un estudio** (`resume_from_checkpoint`):

- Las funciones de las salidas se identificaban por su nombre. Si cambiaba la función, o lo que leía la salida, se devolvían los
  resultados de antes, también en los estudios paramétricos. Ahora cuenta su código. Los puntos de control de versiones
  anteriores se simulan de nuevo.
- Al reanudar con otros ajustes se empezaba de cero y el punto de control del otro estudio se perdía. Ahora se le cambia el
  nombre, y el aviso dice cuál es el nuevo.
- Con menos archivos climáticos o modelos que la primera vez, se perdían los casos de los demás. Ahora se quedan.
- Cambiar `keep_df` o las opciones de Pareto ya no obliga a simular otra vez.

**Los archivos climáticos en una carpeta con `.epw` en su nombre** (por ejemplo, `mis.epws`) tenían todos el mismo nombre en los
resultados, y la optimización tomaba el segundo por el primero.

**Las carpetas de las simulaciones.** Con varios procesos, `keep_sim_files='non-dominated'` no borraba nada hasta el final; ahora
borra al terminar cada generación. `keep_sim_files='none'` solo borra las carpetas de sus propios procesos. Y
`sim_files_extensions='*'`, que borraba todos los archivos con `sim_files_policy='keep'`, es un error.

**Los candidatos repetidos, con varios procesos.** Si los parámetros son listas de opciones, el algoritmo pide muchas veces el
mismo candidato. Con un proceso, besos recuerda sus resultados. Con varios, cada proceso lo simulaba otra vez: en un ejemplo, 160
simulaciones en lugar de 70. Ahora se simula una vez, y la tabla es la misma.

**Los modelos con objetos `HVACTemplate` y varios procesos (importante).** EnergyPlus expande esos objetos en la carpeta de trabajo,
con archivos de nombre fijo, y todos los procesos comparten esa carpeta. Una fila podía salir con los resultados de otra, sin
ningún aviso: con 2 procesos, que es el valor por defecto de `run_parametric_simulation()`, fallaron 11 filas de 30 y una tenía
la energía de otra; en una optimización, 3 evaluaciones de 40. Ahora cada modelo se expande en su propia carpeta y salen todas
bien. **Conviene repetir los estudios de modelos con `HVACTemplate` hechos con varios procesos.** Los modelos que prepara
`AddAccis` no tienen estos objetos, porque accim ya los expande.

**Reanudar con otros rangos.** Si se sorteaba otra vez el plan con otros rangos (o con otro filtro m-n), la reanudación seguía con
el plan anterior y daba sus resultados. Ahora es un error. También cuenta el contenido de los archivos de los `Schedule:File`.

**Lo que una reanudación no veía.** Si cambiaba el código de una función, el estudio ya se simulaba de nuevo. No era así si lo que cambiaba era un módulo propio
al que esa función llama, la clase de un objeto que hace de función, o un archivo que no es el de un `Schedule:File`: el de un `Table:Lookup`, un
`Schedule:File:Shading` o un `Construction:WindowDataFile`, el módulo de un plugin de Python, o el perfil que elige un parámetro del estudio. Se devolvían los
resultados de antes, sin aviso. Ahora cuentan todo lo que la función nombra y el contenido de todos esos archivos, en los estudios paramétricos y en las
optimizaciones.

**Dos estudios por turnos en la misma carpeta.** Si se reanudaba un estudio paramétrico con el punto de control de otro del que no servía nada (el mismo plan con otra función,
por ejemplo), se escribía encima, y el otro se perdía. Ahora se le cambia el nombre, como en las optimizaciones, y el aviso dice cuál es el nuevo: basta con
dar esa ruta en `resume_from_checkpoint` para seguir con él. Con menos archivos climáticos o modelos que la primera vez, los resultados de los demás también se
quedan.

**Lo que sigue sin verse.** El contenido de un archivo que la función abre por su cuenta, los módulos que importa un plugin de Python y, a veces, otra versión de los
paquetes instalados, accim entre ellos. Después de un cambio así conviene simular desde cero, y la guía lo dice (*Long runs*).

**Unir sesiones** (`merge()`):

- `pareto-optimal` se calcula de nuevo entre las evaluaciones de todas las sesiones. Antes, cada una conservaba los suyos, y
  quedaban como óptimos candidatos que otra sesión mejoraba (4 de 16 en un ejemplo). Solo se hace si las dos sesiones
  tienen los mismos objetivos y las mismas restricciones. Si no, cada fila conserva lo que tenía y un aviso dice por qué.
- Las tablas diarias y del periodo completo, y las listas de archivos CSV, son las de todas. Antes, solo las de la primera.
- Unir resultados en J con otros en kWh/m2 es un error. Antes, la energía quedaba en dos columnas con huecos.

**Cargar dos resultados en la misma sesión.** Con `load_outputs_optimisation()`, los del segundo archivo tomaban los nombres de
los objetivos del primero, y si cada uno se minimiza o se maximiza. Ahora tienen los suyos.

**Los lectores de las salidas.**

- Volver a llamar a `set_output_readers()` sin `set_problem()` daba los valores de las salidas nuevas con los nombres de las
  anteriores en los estudios paramétricos. Volver a llamar a `set_parameters()` sorteaba los planes en los rangos de antes. Ahora
  los dos casos son un error que pide `set_problem()`.
- Un lector de una clase propia (una subclase de `MeterReader`, por ejemplo) se leía en los estudios paramétricos como uno de
  besos, sin aviso. Ahora lee a su manera, como en las optimizaciones.
- Una función `lambda` de un módulo, o un método de un objeto, hacía fallar todas las simulaciones paramétricas. Ahora funcionan.
  Con varios procesos, las que Python no puede enviar son un error antes de simular.
- Una salida que solo se enseña (`add_outputs`) con el nombre de otra columna paraba la optimización al final, después de todas
  las simulaciones. Con varios procesos, y en los estudios paramétricos, su valor sustituía al de la otra columna, también si
  era un objetivo, sin aviso. Ahora se quita si es la misma lectura, y si no, es un error que pide otro nombre.
- Algunas salidas del EMS solo existen con ciertas opciones: las de la apertura automática y la regla del modo mixto, las del limitador de
  la deriva (`DriftLimitedHours_<zona>`...) y `Tout_metric`. En un estudio con `hvac_mode=[1, 2]` o con `drift_mode=[0, 1]` que las leyera,
  las simulaciones sin esa opción fallaban y perdían todos sus resultados. Ahora esas celdas quedan vacías (NaN), y un aviso dice qué
  salidas son y qué opciones necesitan. Las tablas horarias, diarias y mensuales que piden esas salidas dejan fuera
  las simulaciones que no las tienen, con un aviso que dice cuántas son. Antes, una sola hacía fallar la tabla entera.
- **La frecuencia de las salidas se puede escribir con mayúsculas o sin ellas**: `'hourly'` y `'Hourly'` son lo mismo. Antes, un estudio con
  `'hourly'` (o con `'Timestep'`, como lo escriben los modelos) hacía todas las simulaciones y luego decía que habían fallado todas. Una
  frecuencia que no existe, o la clave `'*'` en una variable, es un error antes de simular. Comprobado con EnergyPlus 25.1: con las dos
  formas de escribirla salen los mismos valores, dígito a dígito.
- Un problema hecho a mano con besos (`sim.problem = EPProblem(...)`) daba, en los estudios paramétricos, los valores de las salidas de
  `set_output_readers()` con los nombres de las del problema, sin aviso. Ahora se leen las del problema.
- Una optimización con varios procesos y una función `lambda` se paraba con un error que no decía cuál era, o no terminaba nunca. Ahora es
  un error antes de simular que nombra la salida.

**Los errores.** La columna `simulation_error` dice cuál es el primer error grave del archivo `.err` de EnergyPlus. Antes, solo decía
el comando. Y si muere un proceso de una optimización, el error dice la causa probable: casi siempre, una función definida en el
cuaderno, que los otros procesos no encuentran.

**Otros.** `estimate_optimisation_sims()` cuenta las simulaciones de todos los modelos del estudio, y ya no cambia sus archivos
climáticos. `set_parameters()` admite un estudio solo con `additional_params`. Un plan con celdas vacías en `epw` o `idf` dice en
qué filas. Un parámetro adicional no puede llamarse como uno de accim (`air_velocity`, `category`…): los estudios paramétricos
nunca lo aplicaban. Dos modelos cuyos nombres solo se distinguen en las mayúsculas son un error: en Windows, las filas de los dos
tenían los resultados del segundo.

## 139. Las unidades y los grupos de las figuras del módulo paramétrico

La entrada de `TODO.md` sobre los resultados del módulo paramétrico dejaba cinco cosas en sus figuras. Al comprobarlas
apareció otra (punto 4).

**1. Unos resultados en kWh/m² que se guardan y se vuelven a cargar.** `normalize_outputs()` apunta en la sesión que
la tabla está en kWh/m², y eso no va en el archivo. Al cargarla en otra sesión, las figuras la dividían otra vez entre
3,6e6: 1 kWh/m² se dibujaba como 2,8e-07. Ahora la unidad de cada columna es la de su nombre
(`Heating:Electricity_kWh/m2`, `[kWh/m2]` o `[J]`) y, si el nombre no la tiene, la de su tabla, como antes. En
`plotting.py`, `_plot_units()` y `_in_plot_unit()` lo hacen para todas las figuras, en lugar de cuatro copias del
mismo código.

**Ojo con los totales propios.** Una columna en kWh/m² que se añade a esa tabla necesita la unidad en su nombre
(`Total energy [kWh/m2]`). Sin ella, en la tabla cargada se toma por J.

**2. El agua y las emisiones no son energía.** Por la palabra «Facility», `Water:Facility` (m³) y `CO2:Facility` (kg)
se tomaban por energía en J: `normalize_outputs()` los dividía entre 3,6e6 y entre la superficie, y añadía `_kWh/m2` a
sus nombres. Ahora decide el recurso del contador, que está en su nombre antes del lugar (`Water:Facility`) o al final
(`Cooling:Water`). Los recursos son los de EnergyPlus 9.1 a 26.2 (`_meter_resource()`, en `analysis.py`). Con los
1.277 contadores de 113 archivos de ejemplo de EnergyPlus 25.1:

| Contadores | Antes | Ahora |
| :--- | :--- | :--- |
| Los 159 que no están en J: se tomaban por energía | 59 | 0 |
| Los 1.118 que están en J: no se tomaban por energía (`Diesel:Plant`, `SolarAir:HVAC`...) | 35 | 11, con nombres propios de su modelo |

**3. Las figuras.** Lo que cambia al repetirlas:

| Figura | Antes | Ahora |
| :--- | :--- | :--- |
| Frente de Pareto con `color_by` | la escala iba del menor al mayor valor de todas las soluciones. En la figura de la prueba, de 30 a 1.964 h, y el frente, de 30 a 37 h, era de un solo color | la escala es la de los puntos del frente |
| Hexágonos (`plot_parametric_density_2d()`) con paneles | cada panel, con su escala y con hexágonos de otro tamaño: el amarillo era 18 simulaciones en uno y 2 en el otro | los mismos hexágonos y una escala para todos; `share_color_scale=False` da la de antes |
| Las que tienen dos o más grupos (`hue`) | los colores de matplotlib: con protanopia, el segundo y el tercero son el mismo | doce colores que se distinguen, y un marcador, un trazo o una trama para cada grupo |

Las figuras sin `hue`, con un solo grupo o con números en `hue` no cambian.

**Los colores están elegidos con un cálculo**: se simula cómo se ven con protanopia, deuteranopia y tritanopia (las
matrices de Machado y otros, 2009) y se mide la distancia entre ellos (en OKLab × 100). La menor entre dos seguidos
pasa de 0,7 a 11,4 con protanopia, de 3,9 a 9,6 con deuteranopia y de 10,7 a 15,7 con tritanopia. Están en
`GROUP_COLOURS`, y las otras señales, en `GROUP_MARKERS`, `GROUP_DASHES` y `GROUP_HATCHES` (`hourly_plotting.py`). Lo
que elige el usuario va primero: `style`, `markers`, `dashes`, `scatter_kws`, `line_kws` y los colores de matplotlib
(`axes.prop_cycle`).

**4. El nombre de la imagen del frente de Pareto.** Con un contador en `color_by` o en `size_by`, el nombre llevaba
sus dos puntos, y Windows guardaba la imagen escondida en un archivo vacío y sin extensión. Con un contador en los
dos, o con una columna en kWh/m², era un error. Ahora tiene `_` en su lugar, en todos los sistemas.

**Qué hay que repetir**: lo que se calculó con las columnas de agua o de emisiones después de `normalize_outputs()`, y
las figuras de tablas normalizadas en otra sesión. En las páginas de los cuadernos 08, 10, `wf1`, `wf2` y `wf4` hay
figuras que cambian de aspecto; están por ejecutar de nuevo.

## 140. Los valores de un estudio que tienen que estar de acuerdo, y los límites del modelo personalizado

`AddAccis()` y `modify_accis()` rechazan algunos pares de valores, y el plan completo de un estudio (`sampling_full_set()`) deja fuera
las filas que los tienen. Los planes propios, los de rangos y las optimizaciones las simulaban: EnergyPlus se paraba sin decir por
qué, o daba los resultados de otra cosa sin ningún mensaje. Y nada miraba los límites del modelo personalizado (norma 99). Las
decisiones son provisionales y están en `notes/decisions.md` (2026-12-31).

**1. Cada simulación de un estudio mira sus pares de valores**, cuando su modelo ya tiene todos los parámetros y en cualquier orden,
como desde el 29 de diciembre con los límites de las consignas (sección 133). Un par que no vale es una simulación que falla con un
mensaje, sin ejecutar EnergyPlus: una fila sin resultados, con el mensaje en `simulation_error`, o un candidato sin objetivos en una
optimización. El estudio sigue. Lo que hacía antes cada uno (EnergyPlus 25.1, modelo de ejemplo de dos zonas, Sevilla; las horas, del 1 al
14 de mayo):

| Par de valores | Antes |
| :--- | :--- |
| `ventilation_control` 2, 3 o 4 con `hvac_mode` 1, si el control es un parámetro del estudio | EnergyPlus se paraba. Con 4, y el control antes que el modo en el plan, la fila tenía los resultados de 0 |
| las dos diferencias de temperatura del factor de apertura, iguales | EnergyPlus se paraba, también con climatización completa |
| la diferencia máxima por debajo de la mínima, donde las ventanas las usan | otra apertura: 27,8 h de ventilación en vez de 30,5 con el control 2 del modo mixto, y 68,8 en vez de 80,0 con el 3 |
| con `drift_mode` 2, una ventana más estrecha que dos veces la tolerancia de las consignas | EnergyPlus se paraba |
| un límite inferior del modelo personalizado por encima del superior | una consigna que no sigue la temperatura exterior |

El primero es el más importante: en una optimización de prueba con el control antes que el modo, 4 de los 8 candidatos eran (4, 1) con
los resultados de (0, 1), y los cuatro estaban en el frente de Pareto. Un estudio sin `ventilation_control` no cambia: con
`hvac_mode` 1, un modelo con la apertura automática sigue teniendo el control 0.

Solo se mira lo que la zona usa, para no parar lo que hoy da buenos resultados: las diferencias al revés, en ventilación natural y con los
controles 2 y 3 del modo mixto; la ventana del limitador, no en ventilación natural; y los límites, no con pendiente 0 ni si el último
régimen es `'always'`.

**2. Los modificadores de `max_wind_speed` y de `min_outdoor_temp_offset` rechazan un valor negativo**, como `AddAccis()`. En modo mixto
no se abría ninguna ventana, sin un mensaje (3,2 h de ventilación con 6 m/s y 7 K). Un modelo que ya tiene uno sigue como estaba.

**3. `set_parameters()` avisa** si algunas simulaciones del estudio no van a poder hacerse: dos rangos que se solapan
(`custom_lower_limit` de 5 a 25 con `custom_upper_limit` de 20 a 35), o un valor que no va con el que tienen los modelos. Importa sobre
todo en un análisis de sensibilidad, que necesita todas las filas. Y `sampling_full_set()` deja fuera también los límites cruzados y los
valores negativos.

**4. Los límites cruzados del modelo personalizado son un `ValueError`** en `AddAccis()`, `zone_arguments`, `modify_accis()`, los regímenes
de `custom_regimes`, los estudios y la interfaz; las preguntas de la consola piden otra vez el superior. Con los coeficientes de
ASHRAE 55 y los límites 33,5 y 10 °C, la consigna de refrigeración era siempre 31,69 °C; con 10 y 33,5 °C va de 25,97 a 29,22 °C (del 1 de
mayo al 15 de julio). Un límite que no se da vale 0, así que `custom_cooling_lower_limit=10` sin el superior también es un error, y sin
ninguno de los dos hay un aviso. `modify_accis()` rechaza los dos de una misma llamada, y avisa si la llamada da uno solo que queda al otro
lado del que conserva la zona, para no parar un script que los cambia en dos llamadas.

**5. Los estudios de modelos que ya tienen el ACCIS en otro modo.** Un parámetro solo cambia su propio valor. Si el modelo está en
climatización completa o en ventilación natural, sus simulaciones con `hvac_mode` 2 conservan el control 0 y abren las ventanas del
todo, mientras que el mismo estudio con el modelo sin el ACCIS tiene la apertura automática. `set_parameters()` avisa ahora, y dice
cómo tenerla: `modify_accis(building, hvac_mode=2)` antes del estudio.

## 141. Los ocupantes de los CSV antiguos, y las comparaciones de `wrangled_table()` entre simulaciones distintas

Son las dos cosas que `Table` podía decir, según `TODO.md`, y la misma pregunta en las columnas de comparación: ¿qué simulación que falta, o que
está repetida, da un número sin ningún aviso?

**1. `Table` divide los ocupantes de los CSV de accim 1.1.0 o anterior.** En esos modelos, `People Occupant Count_<zona>` es la suma de los timesteps
de cada fila (sección 130). El IDF que está junto al CSV lo dice (`Summed`), y el `.eio`, o si no el IDF, cuántos timesteps tiene cada hora. Medido
con EnergyPlus 25.1 en el modelo de ejemplo, 6 y 7 de mayo, 6 timesteps por hora; valor máximo de una zona:

| Tabla | Antes | Ahora |
| :--- | :--- | :--- |
| Hora | 24,110 | 4,018 |
| Día | 216,99 | 1,507 |
| Mes y periodo de simulación | 433,99 | 1,507 |
| Día y periodo de simulación, desde las horas | 9,041 | 1,507 |

Un aviso nombra los archivos que se dividen, y otro, los que no se pueden comprobar, que se quedan como están. Nada más de `Table` depende de esa
columna: de 203 columnas, y de las 34 y 58 de los indicadores, solo cambian las dos de los ocupantes. El código está en
`accim/data/postprocessing/occupant_counts.py`.

El `.eio` va antes que el IDF porque EnergyPlus no siempre usa el número del IDF: con `Timestep, 7` usa 6, y con `ConductionFiniteDifference`, 20.

**2. Una categoría solo se compara con la de referencia donde las dos tienen las mismas simulaciones, con las mismas horas en cada una.** En estos
casos todas las simulaciones gastan la misma potencia, así que cualquier ahorro es falso:

| Caso | Ahorro antes | Ahora |
| :--- | :--- | :--- |
| Falta una de las dos ciudades que `vars_to_keep` deja fuera, o su salida | 50 % | Sin valor, con aviso |
| Un periodo de simulación de 2 horas frente a uno de 3 | 33 % | Sin valor, con aviso |
| Un mes con la mitad de las horas | 50 % | Sin valor, con aviso |
| Un CSV repetido en `datasets` | 50 % | Se lee una vez: 0 % |
| Dos tandas que solo distingue el sufijo (`NS_X` y `NS_new`) | 50 % | Una fila para cada una: 0 % |

Las sumas se quedan en sus columnas, y el aviso dice qué falta: `'CM_3' lacks EPW_City_or_subcountry=Aberdeen in ASTtol=AT_0.1`. Las horas se cuentan;
no se mira cuáles son. Las simulaciones de las dos categorías se emparejan por las variables que se quedan fuera y tienen algún valor en común. Las demás cambian con
la categoría (`CAT` con la norma), y siempre faltarían. El código está en `accim/data/postprocessing/compared_rows.py`.

**3. Los modos de climatización se comparan con sus controles de ventilación por defecto.** Con `AddAccis(hvac_mode=[0, 1, 2])`, `HM_1` tiene `VC_0`, y `HM_2`,
`VC_4`. El control cambiaba con el modo, así que cada modo tenía su propia fila y no se comparaba nada, sin aviso. Si cada modo tiene un solo control,
este ya no está en las filas; los nombres de las columnas no cambian (`HM_0`, `1-(HM_2/HM_0)`).

**4. Las categorías que no coinciden con la de referencia en ninguna fila tienen un aviso**, que dice con qué variables cambian y cuáles hay que agrupar
o dejar fuera. Es lo que pasa con dos normas, cada una con sus categorías (`CAT`).

**5. En las figuras, una combinación que no se simuló deja su panel vacío.** Antes `scatter_plot_with_baseline()` se paraba, `scatter_plot()` también con
líneas de ajuste, y `time_plot()` podía perder la leyenda. La figura con caso de referencia avisa además de los puntos que comparan
simulaciones con otras horas, y los dibuja.

**6. De paso.** `wrangled_table(reshaping='unstack')` se paraba con un `KeyError` si una variable agrupada tenía un solo valor. Y la suma de una salida sin
ningún valor en un día o en un mes era 0; ahora no tiene valor.

**Verificación.** Con el código anterior fallan 62 de las 139 pruebas de `test_compared_rows.py` y `test_simulation_csv.py`, y 11 de las 22 de
`test_occupant_counts.py`. Además, 1.330 diseños al azar, con simulaciones que faltan, sufijos, controles y meses distintos, se compararon con el código
anterior y con una cuenta aparte de lo que tiene cada celda. De 189.884 comparaciones, solo se quedan sin valor las 2.080 en las que las simulaciones no son las de la
categoría de referencia; donde las filas son las de antes, las sumas y las demás comparaciones son idénticas. Con los tres modos de climatización y sus controles por defecto, del 6 al 8 de mayo en Sevilla, salen 2,43, 0,0 y 0,83 kWh/m2, con
ahorros del 100 % y del 66 %; antes, ninguno.

## 142. Los estudios de varios modelos leen cada salida una vez, y los meses de los archivos con horas

**1. Las columnas con un número.** En un estudio de varios IDF, `select_outputs()` da una fila por cada IDF que tiene la
salida, y `set_output_readers()` hacía una columna de cada fila: `Heating:Electricity`, `Heating:Electricity_1`... Todas
tenían los mismos valores, los de las simulaciones de todos los modelos: el número no era el de un modelo, que se sabe por la
columna `idf`. Ahora las filas con la misma salida, nombre, frecuencia y función son una sola columna, y un mensaje dice qué
salidas tenían varias. **En los guiones hay que escribir el nombre sin el número**, y `minimize_outputs` de `set_problem()`
lleva un valor por salida (si hay más o menos, un `ValueError` las enumera).

**2. Las salidas que solo tiene alguno de los modelos.** Todas las simulaciones leían las salidas de todos los modelos, así que
las de un modelo sin alguna de ellas fallaban. Ahora esa salida queda vacía (NaN) en ellas, y un mensaje dice cuáles son y de
qué modelos. Un estudio de dos modelos, uno con un equipo de gas y otro sin él (EnergyPlus 25.1, dos días de julio):

| | Antes | Ahora |
| :--- | :--- | :--- |
| Columnas de los resultados | 8, tres de ellas repetidas | 5 |
| Simulación del modelo sin gas | fallaba (`KeyError`), sin ninguna de sus salidas | 190,9 MJ de electricidad, sus temperaturas y el gas vacío |
| Optimización de la electricidad, con las otras salidas solo mostradas | un error después de todas las simulaciones | sus resultados |

Los objetivos y las restricciones de una optimización no pueden quedar vacíos: el algoritmo tomaría el NaN por un resultado,
así que esas evaluaciones siguen fallando. `run_sensitivity_analysis()` deja fuera, con un aviso, una salida con valores
vacíos, porque SALib da ceros para ella con Sobol, como si ningún parámetro la cambiase.

**3. La media de los meses.** En un archivo con salidas horarias y mensuales, la media de una salida mensual en la tabla del
periodo (`get_output_df(frequency='runperiod')`) contaba igual todos los meses, también uno con dos días. Ahora cada mes cuenta
los días que tiene en el periodo, como ya hacían los archivos sin salidas horarias (sección 132). Temperatura operativa media de
una zona, en °C:

| Periodo | Con su salida horaria | Con la mensual, antes | Con la mensual, ahora |
| :--- | ---: | ---: | ---: |
| 15 de enero a 10 de marzo | 23,21 | 23,24 | 23,21 |
| 28 de junio a 10 de agosto | 27,76 | 27,53 | 27,76 |
| Un año | 24,94 | 24,93 | 24,94 |

Las sumas, los mínimos, los máximos y las tablas diarias y mensuales no cambian.

**4. De paso.** `get_hourly_df()` dejaba fuera, sin decirlo, una salida con los valores horarios en las celdas
(`return_time_series`) si alguna celda estaba vacía; ahora la incluye. Una celda vacía en la columna `func` de las tablas de
salidas se tomaba por la función del lector, y fallaban todas las simulaciones. Y los resultados de un estudio que se reanuda
desde un punto de control con otras salidas ya no llevan las columnas de aquellas, vacías.

## 143. `run_ep()` simula los archivos cuyos nombres tienen acentos

Era una entrada de `TODO.md`: hasta ahora `run_ep()` solo avisaba (sección 131, punto 2), y había que cambiar los nombres. **Ya no hay que cambiar nada**: los IDF, los EPW y la carpeta
pueden tener acentos o cualquier otro carácter, con los dos backends y en la interfaz. El aviso se ha quitado, porque no queda ningún caso en el que haga falta.

**Cómo lo hace.** EnergyPlus simula en una carpeta propia, con otros nombres, y recibe las rutas relativas a esa carpeta, que no tienen acentos aunque la carpeta los tenga. Al terminar
cada simulación, sus archivos pasan a la carpeta de trabajo con sus nombres. Las simulaciones que ya salían bien se ejecutan igual que antes.

| Caso | Qué pasa |
| :--- | :--- |
| La simulación falla | sus archivos llegan a la carpeta con sus nombres, menos los CSV, y el error da la ruta de su `.err` |
| Se interrumpe (Ctrl+C, o se cierra la ventana) | no llega ninguno de sus archivos, que están a medias, y los de una simulación anterior se quedan como estaban |
| Un resultado anterior está abierto en Excel | se intenta durante 3 segundos; después la simulación cuenta como fallida, y el error dice en qué carpeta está el archivo nuevo, con su nombre |
| Nombres que serían iguales sin acentos (`Cadiz` y `Cádiz`) | cada simulación tiene su carpeta, así que no se mezclan |
| Rutas de 260 caracteres o más | funcionan: antes EnergyPlus se paraba |
| Carpetas de red (`\\servidor\carpeta`) | tienen sus CSV: antes, con el EMS, no se escribían, aunque los nombres no tuvieran acentos |

**Comprobado** archivo por archivo contra la misma simulación sin acentos, con EnergyPlus 9.4, 9.6, 25.1, 25.2, 26.1 y 26.2 y con los dos backends: son los mismos archivos con el mismo contenido.
Solo cambian las fechas, las horas y las rutas que hay dentro de `.rvaudit` y de `Sqlite.err`.

**También se han corregido** cosas que aparecieron por el camino:

- Backend de la API con varios procesos: al interrumpir, los archivos a medias sustituían a los de una simulación anterior y se borraban sus CSV.
- Backend de la API: se perdía la carpeta `eplus_ghedesigner_outputs`, que EnergyPlus 26.2 crea al dimensionar un campo de sondeos geotérmicos.
- `run_ep()` con la salida redirigida a un archivo se paraba con `UnicodeEncodeError`, antes de simular, si un nombre tenía un carácter que no es de la página de códigos de Windows (`Łódź`).
- `estimate_results_size(simulate=True)` mide también los IDF con acentos.

**Una revisión independiente** encontró otros doce defectos, nueve de ellos de antes, ya corregidos. Los que se notan:

- `run_ep(backend='api')` y `run_simulations()` sustituían dos archivos del usuario, `GHTIn.idf` y `BasementGHTIn.idf` (las entradas de Slab y Basement), por los de trabajo de EnergyPlus.
- Una carpeta del usuario con el nombre de un CSV de resultados (`modelo[Sevilla.csv`) se borraba con todo su contenido si la simulación fallaba.
- Con la API, el `.eso` de una simulación anterior se quedaba como si fuera nuevo si la nueva no tenía salidas.
- Los objetos `Schedule:File` con rutas que tienen `ñ`, `à` o `è` no se encontraban, porque eppy lee esas letras como otras. Y con una coma, un punto y coma o un `!` en la ruta de la carpeta, `run_ep()` se paraba,
  y `AddAccis()` podía escribir un IDF que no se puede leer: ahora lo primero funciona, y lo segundo es un error que pide cambiar el nombre de la carpeta.
- Al reiniciar el kernel de un cuaderno, los procesos de la API se quedaban abiertos para siempre (233 MB cada uno). Ahora terminan con él.
- `run_simulations()` con un IDF y varios EPW guardaba solo los resultados del último, sin decirlo. Ahora avisa antes de simular.

**Sin medir**: las versiones 9.1 a 9.3, 9.5 y 22.1 a 24.2, que no están instaladas aquí (se les aplica la misma regla), y EnergyPlus instalado en una carpeta con acentos. **Sin corregir**: con la API y
`processes=0`, un Ctrl+C puede perderse; las simulaciones siguen hasta el final y no se pierde ningún archivo (corregido el 1 de enero de 2027: sección 158).

## 144. El último paso de tiempo del día en ESP CTE, las horas y los días de los programas del EMS, y sus comentarios

**1. ESP CTE no tenía consigna de ventilación en el último paso de tiempo de cada día.** `SetVST` elige la de la norma 0 por la
hora, con `CurrentTime < 7`, `< 15`, `< 23` y `< 24`. En el EMS, `CurrentTime` es la hora en que acaba el paso de tiempo: 24,0 en
el último, en el que no se cumplía ninguna. `VST` es una variable de todas las zonas, así que la zona se quedaba con la de la
zona cuyos programas se habían ejecutado antes: 20,9 °C en vez de 22,0 junto a una zona con ASHRAE 55 (Chicago, enero), con
1, 2, 4, 6 y 60 pasos por hora. La última condición es ahora `else`. Electricidad de la climatización en un año en Sevilla del
modelo de ejemplo en modo mixto (EnergyPlus 25.1):

| | Antes | Ahora |
| :--- | :--- | :--- |
| ESP CTE en las dos zonas, ocupación de oficina | 10.483,878 kWh | igual |
| ESP CTE y ASHRAE 55, ocupación de oficina | 8.931,197 | igual |
| ESP CTE y ASHRAE 55, siempre ocupadas, `ventilation_control=0` | 11.065,913 | 11.066,079 |
| ASHRAE 55 y ESP CTE, siempre ocupadas, `ventilation_control=0` | 11.309,554 | 11.263,439 |
| ESP CTE y ASHRAE 55, siempre ocupadas, `ventilation_control=4` | 8.304,919 | 8.303,397 |
| ASHRAE 55 y ESP CTE, siempre ocupadas, `ventilation_control=4` | 8.508,732 | 8.507,403 |

**2. Las consignas de calefacción y refrigeración de ese paso de tiempo son correctas**, aunque sus líneas tienen la misma
condición: `RunACCIS_<zona>` devuelve a la zona su ACST y su AHST del paso anterior, que son los de la noche. Con la consigna de
ventilación no lo hace: la guarda, pero no la devuelve. Esas líneas no han cambiado (`notes/decisions.md`).

**3. Los modelos de versiones anteriores.** accim reconoce el `SetVST` de otra versión comparándolo línea a línea, para volver a
escribirlo cuando cambia el código de las normas. `without_the_last_timestep()` da las líneas de antes, y
`vst_lines_of_earlier_versions()` tiene tres versiones: la de accim 1.0 y 1.1, la del desarrollo hasta el 29 de diciembre y la de
hasta el 31. El aviso de las normas cuya consigna de ventilación cambia no nombra ESP CTE por esta línea.

**4. Las demás condiciones sobre la hora y el día** no dejan fuera ni cuentan dos veces ningún paso de tiempo. Medido, con horario de
verano: las de la hora (`CurrentTime`, `Hour` y `Minute`), con los doce números de pasos por hora de 1 a 60 en EnergyPlus 25.1, y con
1, 4, 6 y 60 en 8.9, 9.0.1, 9.4, 9.6, 25.2, 26.1 y 26.2. Solo en 25.1: las de la temporada de refrigeración (`DayOfYear`), al cruzar el
año, con la del hemisferio sur y en un año bisiesto. Las de `CurrentEnvironment` y `WarmupFlag` solo se han leído.
`tests/core/test_hours_and_days.py` lo comprueba con EnergyPlus 25.1, y falla si un programa de accim tiene una condición sobre la
hora que no está en su lista.

**5. Los programas del EMS ya no tienen comentarios.** El formato `compressed` de eppy escribe el modelo en una línea, y el primer
campo que empezaba por `!` comentaba el resto: EnergyPlus se paraba con los modelos en memoria con el ACCIS guardados así. Lo que
decía `WarnMissingHook` (que el modelo necesita accim para simularse) está en un objeto `Output:PreprocessorMessage`, que
EnergyPlus copia al principio del archivo `.err`. Y `zones_of_programs_of_file()` busca los programas de los hooks en el texto de
un IDF sea cual sea su formato: antes no los encontraba en un archivo de una línea.

**6. Las consignas basadas en el PMV sin temporada de refrigeración.** Con el mismo día en `cooling_season_start` y
`cooling_season_end`, ninguna línea daba valor a `CoolingSeason` y EnergyPlus se paraba. El programa `set_cooling_season` empieza
ahora por `set CoolingSeason = 0`, solo en esos modelos: los demás no cambian.

**7. Lo que no ha cambiado.** Las consignas que dependen de la hora cambian un paso de tiempo antes de la hora (la de las 8 h, a las
7:50 con 6 pasos por hora y a las 7:00 con uno), porque la condición es `CurrentTime < 8`. Con `<=`, la electricidad de un año en
Sevilla con aire acondicionado bajaría un 0,16 % con ESP CTE (de 11.999,97 a 11.980,88 kWh; un 0,85 % con un paso por hora) y un
0,36 % con AUS Williamson. Es una decisión del autor; la guía de uso lo dice.

## 145. Los años de las tablas horarias, los pases que el `.eio` no enumera y las salidas con horario propio

Son los tres casos que la sección 135 dejó con un aviso o con otra fecha.

**1. Los años.** El CSV de EnergyPlus no los tiene, pero el `.eio` sí, desde EnergyPlus 9.0. Las tablas siguen empezando
en 2023 (o en 2022, 2021 o 2024, si hay un 29 de febrero), y ahora los años de los demás periodos se cuentan desde ese
según lo que dice el modelo:

| Caso | Antes | Ahora |
| :--- | :--- | :--- |
| Dos periodos con fechas comunes (del 20 de diciembre de 2022 al 10 de enero de 2023, y del 25 de diciembre al 5 de enero), en las tablas de los ESO | El segundo, un año después | Cada uno con sus fechas; las tablas de los días y de los meses tienen una fila por periodo |
| Julio de 2022 y después enero de 2022, en las tablas de los dos archivos | Enero, en 2024 | Enero, en 2023 |
| Fechas en formato ISO 8601 (`OutputControl:Timestamp`, desde EnergyPlus 25.1) | La tabla horaria empezaba el 1 de enero y tenía los días de diseño, con un aviso; las demás tablas daban un error | Todas llevan los años del archivo |
| Fechas del principio de cada intervalo (la otra opción de ese objeto), con salidas de cada paso | 73 horas en vez de 72: cada hora tenía un paso de la anterior | 72 horas |

EnergyPlus no dice en el `.eio` si el año lo puso el modelo o lo eligió él. Si todos son de los que él elige (2007,
2010, 2011, 2013, 2014, 2015 y 2017), un periodo que retrocede en el calendario se toma por el del año siguiente, como
antes, salvo si en esos años repite fechas de otro anterior: entonces es del mismo año que ese.

**2. Los pases que el `.eio` no enumera.** En la simulación de dimensionado de la climatización con días del archivo
climático (`SizingPeriod:WeatherFileDays`), EnergyPlus no escribe de qué días son. Pero cada uno tiene su línea
`Environment:WarmupDays`, así que ahora se sabe cuántos hay, y sus horas quedan fuera de las tablas (antes se quedaban,
con un aviso: 415 de 848 tablas de una muestra).

**3. Las salidas con horario propio.** Si el horario deja valores fuera, EnergyPlus escribe los demás en el CSV con
fechas que no son las suyas. Ahora se leen del ESO de la simulación, si está junto al CSV con el `.eio` y con su nombre.
Para no leer el ESO de otra simulación, accim escribe sus valores como lo haría EnergyPlus en el CSV, y solo los toma si
coinciden todos. Si falta alguno de los dos archivos, se quedan como están, con el aviso. También se quedan así las
salidas de cada paso de los sistemas (`Each Call`) y los archivos con las fechas de `OutputControl:Timestamp`.

**4. La energía de los periodos con fechas comunes.** Las salidas en W se convierten en energía con las horas de cada
mes o periodo, y estas se contaban en el CSV, que tiene cada fecha una sola vez: con periodos del 28 de diciembre al 3
de enero y del 30 de diciembre al 1 de enero, el primero tenía 96 horas en vez de 168. Ahora son las del `.eio`.

**5. La comprobación.** Las tablas horarias, diarias y mensuales de 12 muestras de simulaciones (EnergyPlus 8.9 a 26.2),
con sus años, frente a los registros de los ESO leídos sin accim: de 4.652 tablas, antes no estaban bien 1.371 y ahora
18. De esas 18, 16 son un error que ya se daba (un CSV solo con salidas mensuales, con pases que el `.eio` no enumera y
un mes repetido), y 2 son de una simulación de EnergyPlus 8.9, cuyo `.eio` no tiene años. De las 380 salidas de 241
simulaciones con horarios, 29 tenían valores de otras fechas, y ahora ninguna. Los avisos bajan de 36 archivos a 12,
todos por salidas `Each Call` con horario.

**Qué hay que repetir**: lo que se haya hecho con las tablas de los casos de arriba. Las demás no cambian: de 3.762
archivos CSV que había en el disco, `read_energyplus_csv()` lee lo mismo que antes, salvo en 4 con salidas con horario.

## 146. Para quien viene de la 1.1.0: qué cambia en los resultados sin tocar el script

Medido con 41 scripts en las dos versiones
(EnergyPlus 25.1; casi siempre el modelo de ejemplo de dos zonas, un año), de más a menos:

1. **El aire acondicionado completo se dimensionaba con las ventanas abiertas**, si el modelo las abre en sus días de diseño, como hace el de ejemplo.
   Con los VRF de accim la electricidad baja un 96–99 % (de 265.430 a 6.651 kWh en Sevilla), también con las consignas basadas en el PMV (93–95 %); con los
   equipos compactos del modelo (`ex_ac`), un 15–50 %. Hay que volver a generar y simular todo lo que se hizo con `vrf_ac`, `ex_ac` o `add_vrf_system()`.
2. **Los kWh/m2 de `Table` eran el doble de los reales** (versiones 0.5.0 a 1.1.0): hay que dividir por dos los ya publicados, o rehacer las tablas.
3. **En modo mixto hay que dar `ventilation_control`**: donde el script no lo da (`modify_accis()` y los estudios paramétricos), las ventanas solo se
   abren lo que cada zona necesita, con un 21 % menos de electricidad en Sevilla, un 26 % menos en Chicago y un 56 % menos en Aberdeen, y ningún mensaje lo dice.
   Además, `set VentCtrl` ya no se puede cambiar a mano en un IDF de salida con el valor 4: las ventanas siguen igual.
4. **Las normas locales tienen otras consignas** (3 a 6, 9, 10, 13 a 16, 18, 20 y 21, según sus artículos): de −30 % (CHN Yang, Chicago) a +45 % (CHN GBT50785
   Cold, categoría I, Sevilla) en modo mixto, con el tamaño de los sistemas incluido.
5. **Los VRF de accim son más pequeños** con las consignas que dependen de la temperatura exterior: de un 9 a un 24 % menos de electricidad, y un 39 %
   menos en Sevilla con el modo 1 de EN 16798-1 y ASHRAE 55. **Los días de diseño del IDF tienen que ser los del sitio del EPW**: antes los sistemas eran tan
   grandes que servían también con los de un sitio más fresco, y ahora no. Una oficina con los de Honolulu simulada en Ahmedabad pasa más de 0,5 K de la consigna
   de refrigeración 544 de sus 22.100 horas ocupadas (17 con la 1.1.0, y 50 con días de diseño de Ahmedabad).

No cambian los resultados de `ex_mm` con equipos compactos y el modo de confort 3, ni los de las consignas estáticas de EN 16798-1 y ASHRAE 55 en aire
acondicionado completo con `vrf_mm`, ni los nombres de los ficheros.

La guía de migración (sección 9.5) empieza ahora con una lista como esta. También se han corregido en ella dos cosas que estaban mal: decía que con las
consignas basadas en el PMV la energía cambiaba "un 3 % como mucho" (con `add_vrf_system()` en el modelo de ejemplo es un 93 % menos, por las
ventanas), y que los estudios con `AccimPredefModelsParamSim` tenían antes 0,25 K, 7 K y 6 m/s (tenían ya 0,1 K, 50 K y 50 m/s: solo cambia el control de
ventilación, así que la llamada que daba para recuperar los resultados de antes daba otros).

**Un script que contestaba a las preguntas por la entrada estándar** ya no simula: `run_ep()` toma la versión de EnergyPlus como respuesta a si
seguir, y termina sin simular y sin error. Hay que darle los argumentos (`confirm=True`...).

## 147. Los horarios con nombre repetido, las ventanas que no abren en proporción, el fin de año y tres cosas más

**1. Un horario del modelo con el nombre de uno de accim.** accim añade horarios con nombres fijos (`On 24/7`,
`Control type schedule: Always 4`, `TypOperativeTempControlSch`...) o con los de las zonas (`AHST_Sch_<zona>`). Antes de añadir uno, solo
miraba los del mismo tipo: con un `Schedule:Constant` llamado `On 24/7`, `AddAccis(script_type='vrf_mm')` añadía otro con ese
nombre, y EnergyPlus se paraba (*duplicate name*). Ahora mira los de todos los tipos, sin distinguir mayúsculas, como hace
EnergyPlus, y usa el del modelo. Lo mismo en los puntos de consigna basados en el PMV, en `set_pmv_input_parameters()`, en las funciones que
ponen la ocupación permanente y en los horarios que se leen de un archivo. Los resultados de un modelo cuyo `On 24/7` es constante o anual son
los mismos que los del modelo sin él.

**Si el horario del modelo tiene otros valores que los que accim necesita, ahora hay un aviso.** accim siempre ha usado el del modelo, sin
decirlo. Medido con EnergyPlus 25.1 en el modelo de dos zonas, el 8 y el 9 de julio en Sevilla:

| Horario del modelo, con el valor 0 | Temperatura operativa media de las dos zonas (°C) | Lo que dice EnergyPlus |
| :--- | :--- | :--- |
| Ninguno (los de accim) | 27,7 y 28,0 | - |
| `TypOperativeTempControlSch` | 30,1 y 30,5 (los termostatos siguen la temperatura del aire) | nada |
| `Control type schedule: Always 4` | 46,8 en la primera (sin refrigeración) | 5 errores severos, pero termina |
| `On 24/7` | - | se para |

Los horarios que escribe el EMS, y los que no usa ningún objeto de accim, no tienen aviso.

**2. Las ventanas con las que la apertura automática no se asienta.** El control de ventilación 4, el que tiene el modo mixto por defecto,
cuenta con que el área que abre una ventana (coeficiente de descarga × ancho × alto) es proporcional a su factor de apertura, como en los archivos de
DesignBuilder. Si crecen a la vez el ancho y el alto, el área va con el cuadrado, y las ventanas abren de más y de menos por turnos. La guía decía que solo tardaban más
en llegar a la apertura. Medido en un año en Sevilla, con dos modelos de dos zonas (uno con radiadores, A, y otro con equipos compactos, B):

| Lo que crece del factor 0 al 1 | *e* | Veces que se abren, A y B | Horas a más de 0,5 K por debajo de la consigna de ventilación, A y B |
| :--- | ---: | ---: | ---: |
| El ancho de 0 a 1 | 1 | 642 y 781 | 2 y 2 |
| También el alto, de 0,5 a 1 | 1,5 | 592 y 810 | 2 y 19 |
| También el alto, de 0,3 a 1 | 1,7 | 573 y 1.392 | 2 y 140 |
| También el alto, de 0,05 a 1 | 1,95 | 6.891 y 8.868 | 1.364 y 1.600 |
| El ancho, de 0,01 a 1 (el 1 % abierto con el factor 0) | 1 | 2.794 y 3.208 | 14 y 11 |

*e* es lo que crece el área, en %, por cada 1 % que crece el factor de apertura: el error de una apertura se multiplica en cada paso de tiempo por 1 − *e*. `AddAccis()`,
`modify_accis()` y el modo mixto de los puntos de consigna basados en el PMV avisan ahora, una vez por llamada, de los objetos
`AirflowNetwork:MultiZone:Component:DetailedOpening` con *e* mayor que 1,6, o con más del 0,3 % del área abierta con el factor 0, y dicen cómo corregirlos. No cambia
ningún resultado. El programa podría corregir la curva: está probado, y propuesto en `TODO.md`.

**3. `reduce_runtime()` y el fin de año.** Cambiaba los días y los meses del periodo de simulación y dejaba sus años. Medido con EnergyPlus 9.6 y
25.1, que hacen lo mismo:

| Periodo que se pide | Años del modelo | Antes | Ahora |
| :--- | :--- | :--- | :--- |
| 30 de diciembre a 2 de enero | 2002 y 2002 | EnergyPlus se para | 4 días (2002 y 2003) |
| 30 de diciembre a 2 de enero | en blanco | 4 días | 4 días |
| 1 a 7 de enero | 2002 y 2003 | 372 días | 7 días |
| 1 a 7 de enero | 2002 y 2004 | 737 días | 7 días |
| hasta el 29 de febrero, desde el 1 de febrero | en blanco | 1.124 días | `ValueError` |
| hasta el 29 de febrero, desde el 1 de febrero | 2004 | 29 días | 29 días |

El año final es ahora el primero en el que llega la fecha final, y un mensaje dice que ha cambiado. Una fecha que no existe es un `ValueError` antes de
tocar el modelo. Con `Treat Weather as Actual`, el archivo climático tiene que tener los días de esos años.

**4. `plot_parametric_radar()` sin `metrics`.** Con los grupos de un parámetro numérico (`group_by='custom_offset'`) se paraba con
`cannot insert custom_offset, already exists`, porque las métricas por defecto incluían la variable de los grupos. Ahora la dejan fuera, y si se
pide entre las `metrics`, un `ValueError` lo dice.

**5. `vrf_mm` abre del todo las ventanas llamadas `..._Win`.** No cambia: ahora lo dice la guía. Los componentes de apertura del AirflowNetwork con
ese final en el nombre, el de DesignBuilder, pueden abrirse enteros aunque en el modelo solo se abra una parte de la ventana, o nada. Los que tienen
otro nombre, y todos con `ex_mm`, conservan la parte del modelo. Es una pregunta para el autor, en `TODO.md`.

**6. El control de ventilación no se cambia a mano en una zona con la apertura automática.** Sus programas no leen `VentCtrl`: con otro valor escrito en
`SetInputData_<zona>`, los resultados son los mismos hasta la última cifra, y EnergyPlus no dice nada. En una semana de abril en Sevilla, 32,5 kWh de frío con 4 y con un 0 escrito a mano, y
109,9 de frío y 26,4 de calor con `modify_accis(ventilation_control=0)`. El código se queda como está, porque con `'rule'` el modelo no tiene los programas de los otros controles. La guía y la
guía de migración dicen ahora que se cambia con `modify_accis()`, y una llamada posterior a esa función, con cualquier argumento, escribe los programas del valor que tenga la zona.

**Además**, `set_pmv_input_parameters()` vuelve a admitir `verbose_mode`, el nombre de `verbose` en la versión 0.x: dejó de hacerlo el 29 de diciembre. Una prueba nueva recorre todos los nombres antiguos de la guía de migración.

## 148. Python ya no se cierra al calcular la SET o el PMV después de simular con la API de EnergyPlus

**Qué pasaba.** En Windows, con una versión de Python distinta de la 3.12, el primer cálculo de la SET o del PMV con pythermalcomfort después de cargar la API de EnergyPlus en el mismo proceso (`load_energyplus_api()` o `run_simulation()` en un script o en un cuaderno) cerraba Python sin ningún mensaje de error. Se conocía desde noviembre, pero no su causa: accim solo lo evitaba en sus propias consignas.

**Por qué.** EnergyPlus 25.1 a 26.2 traen su propia biblioteca de Python (3.12). El código que compila numba, que usa pythermalcomfort, busca por su nombre las funciones de Python entre todas las bibliotecas del proceso, y tomaba las de esa otra versión.

**Qué cambia.** `load_energyplus_api()` da a numba las funciones del Python en uso antes de cargar la biblioteca de EnergyPlus. Cuesta 0,15 s, una vez por proceso. Los resultados no cambian.

## 149. Las figuras del módulo paramétrico y las comparaciones de `Table`: lo que encontró otra revisión

Otra revisión independiente comparó las figuras y las tablas de hoy con las de la última versión subida, con resultados inventados: los números son los mismos, salvo lo que ya se decía que cambiaba. Encontró y corrigió esto:

- `Table.wrangled_table()`: una columna que añade el usuario a la tabla y que solo tiene valor en algunas horas (por ejemplo, los grados por encima de 26 °C) se compara como las demás. El control de las horas de hoy contaba solo las que tenían valor y dejaba todas sus comparaciones vacías, con un aviso que no era cierto.
- `Table.wrangled_table()`: las variables que el usuario añade a las filas pueden llamarse `row`, `month` o `category`.
- `plot_categorical_boxplots()`: la leyenda tiene el color y el rayado de los grupos que son números (el modo de confort, la categoría); antes tenía solo sus nombres, y no se sabía qué caja era de cada uno.
- `plot_categorical_boxplots()`: ya no se para con una categoría de pandas que no tiene filas, como las que quita `data_filter`.
- `plot_categorical_boxplots()`: el nombre de la imagen no lleva los `:` ni las `/` de los nombres de los parámetros (en Windows, un archivo vacío o una carpeta más).
- `plot_parametric_density_2d()`: un grupo sin valores ya no da un aviso de seaborn.
- `run_robustness_analysis()`: un clima sin valores en ninguna solución ya no para la figura (le pasaba al código de hoy), y el CSV se escribe antes que ella: un error de la figura ya no hace perder las simulaciones.
- `merge()`: une los resultados en kWh/m² cargados de un archivo con los normalizados en la sesión, y los que no tienen energía con cualquiera. El control de unidades de hoy los rechazaba diciendo que estaban en J.

## 150. Con `'rule'` y los controles de ventilación 0 a 3, una mala medida ya no deja las ventanas cerradas durante meses

**Qué pasaba.** Con `mixed_mode_control='rule'` y los controles 0 a 3, la regla decide con lo que midió en la última apertura: cuánto baja la temperatura operativa (el *efecto*), cuánto más caliente que el exterior queda el aire (el *exceso*) y cuánto se enfrían las superficies en los primeros diez minutos (la *caída*). Solo mide con las ventanas abiertas, así que una medida que las deja cerradas no se corregía nunca. En un año en Sevilla de la casa de ejemplo, una apertura de diez minutos el 13 de enero, en la que las superficies se enfriaron 4 K, las dejó cerradas hasta el 31 de diciembre. En el modelo de dos zonas con 20 cm de hormigón a la vista, ocupado día y noche, en Tampa, un efecto medido con solo 0,18 K entre las superficies y el exterior las cerró 158 horas en junio.

**Qué hace ahora** (`accim/sim/ems/window_rule.py`):

- Cuenta las horas con ocupantes y con las ventanas cerradas (`WinShut_<zona>`). A las 24, olvida lo que las mantiene cerradas: la caída y el exceso vuelven a 0, y el efecto a 1/4 si era menor.
- No mide el efecto si las superficies no están al menos 1 K más calientes que el exterior.

**Por qué 24 horas.** Lo que mide una apertura vale para las mismas horas del día siguiente. En el modelo de dos zonas siempre ocupado, con 3 o 12 horas las ventanas y la refrigeración se turnan más: 148 y 143 veces al año en Sevilla, frente a 47 con 24, y entre 1,2 y 3,1 veces lo de 24 en los cuatro climas probados. Solo se ahorra un 2,4 %, como mucho. Las horas sin ocupantes no cuentan: si contaran, una oficina olvidaría cada fin de semana lo que midió el viernes, y algunos lunes las zonas bajarían de su consigna de calefacción.

**A quién le cambian los resultados.** A nadie que use una versión publicada: `'rule'` no está en ninguna. Con la versión de desarrollo, a los modelos con `'rule'` y los controles 0 a 3 cuyas ventanas pasaban más de 24 horas con ocupantes cerradas (un año, control 0, consumo eléctrico de la climatización):

| Modelo | Antes | Ahora |
| :--- | :--- | :--- |
| La casa de ejemplo, Sevilla, categoría III | 7.036 kWh, 53 aperturas | 5.480 kWh, 2.714 |
| La misma, categoría II (la de la guía) | 9.484 kWh, 237 | 8.342 kWh, 2.187 |
| Dos zonas con cerramientos pesados, siempre ocupado, Tampa | 2.650 kWh, 1.960 | 2.132 kWh, 2.052 |
| Dos zonas, siempre ocupado, Ahmedabad | 10.550 kWh, 1.629 | 10.116 kWh, 1.801 |

Con el horario de una oficina, el modelo de dos zonas da lo mismo en Sevilla, Sídney y Ahmedabad con el control 0 y en Sevilla y Sídney con el 2, y como mucho un 0,9 % menos en los demás casos (un 1,9 % menos con las consignas estáticas de la categoría I en Golden, el mayor de otros 24 casos). En la casa, cuyas ventanas quitan poco calor, muchos de los cambios de la refrigeración a las ventanas fallan: 691 de 870 llevan una planta por encima de su consigna de refrigeración, 0,6 K como mucho y casi todos durante diez minutos.

**En tiempo frío**, la primera apertura después de olvidar puede dejar la zona por debajo de su consigna de calefacción durante diez minutos, como la primera del año: en el modelo de dos zonas siempre ocupado en Londres, con la categoría III, 28 veces al año por más de 0,2 K, y 0,8 K como mucho (antes, 2 veces).

**Con las consignas del PMV** (control 2; los programas tienen las mismas líneas) cambia poco: en Sevilla, con −0,5 y 0,5, 9.609 kWh en lugar de 9.673; con −0,7 y 0,7, lo mismo. En los otros ocho climas de la guía, entre un 2,8 % menos (Shimla, −0,7 y 0,7) y un 0,1 % más.

**Los modelos que ya tienen la regla** conservan el programa anterior, y la comprobación 2 de `verify_accim_simulation()` avisa en los intervalos en los que las ventanas deberían abrirse. `modify_accis(building, mixed_mode_control='rule')` escribe los programas nuevos.

## 151. Los argumentos que deben ser compatibles y el control de ventilación por defecto: lo que encontró otra revisión

Otra revisión independiente comparó los argumentos de `AddAccis()`, de `modify_accis()` y de los estudios con los de la última versión subida. No encontró ningún defecto en el valor por defecto del control de la ventilación: los mismos valores dan los mismos programas por todos los caminos. Encontró y corrigió esto:

- `set_parameters()`: avisa también de los valores que no son compatibles cuando es el estudio el que da el modo HVAC, el control de la ventilación o el modo del limitador con el que se usan, cuando son listas de opciones de límites de consignas distintas y cuando son los límites de un régimen del modelo personalizado. Antes esas simulaciones fallaban con su mensaje, pero sin el aviso previo que promete la guía.
- `AddAccis()`: un modo HVAC que no existe (`hvac_mode=[3]`) es un error. Antes escribía los IDF y EnergyPlus los simulaba sin ningún mensaje con consignas fijas de 20 y 24 °C. El texto de un número (`['2']`) se toma como el número, también para el control de la ventilación por defecto.

## 152. Los avisos de accim señalan la línea del usuario

Python enseña cada aviso con una línea de código. De las 235 llamadas a `warnings.warn` del paquete, 113 no decían cuál, y
salía la de accim que avisa. Las otras 122 daban un número de llamadas hacia atrás (`stacklevel`), casi siempre escrito a
mano, que no contaba el decorador de los nombres antiguos de los argumentos ni las funciones de accim intermedias. De los
141 lugares que avisan en los tests, 105 señalaban una línea de accim. Consecuencias:

- El usuario no sabía qué línea suya corregir. `apply_apmv_setpoints()` por segunda vez en un modelo daba 140 avisos de
  `accim/sim/pmv_index.py` y `accim/_deprecation.py`.
- `AddAccis(hvac_zone_map=...)`, obsoleto y sin efecto, no decía nada: Python esconde los `DeprecationWarning` que no
  señalan el script o el cuaderno del usuario.
- En un cuaderno, cada aviso salía una sola vez en toda la sesión, aunque otra celda tuviera el mismo error.

**Ahora**, `find_stack_level()` (`accim/_stack_level.py`, nuevo, que solo importa `sys`) cuenta las llamadas hasta la línea
más cercana que no es de accim ni de un paquete al que accim llama y que a su vez llama a accim (besos, platypus, eppy,
pandas...). Sustituye a `_level_out_of_accim()`, de `accim/sim/ems/own_names.py`.

| Quién llama a accim | Qué línea sale |
| :--- | :--- |
| Un script o una celda | la suya |
| Una función del usuario a la que llama accim (un hook, una clase que hereda de una de accim) | la de esa función |
| Un hilo, otro proceso o un botón de la ventana | la de accim que avisa: no hay ninguna del usuario |

Los avisos del *nombre* obsoleto de una función, un argumento o un atributo (9 llamadas) siguen como estaban: señalan la
línea que tiene el nombre, también si es de accim, y entonces Python los esconde. Los de un *valor* obsoleto, como el
nombre antiguo de un parámetro en un diccionario, señalan la línea del usuario, que es quien lo ha escrito.

**Para quien mantiene accim.**

- Un aviso nuevo lleva `stacklevel=find_stack_level()`. `tests/core/test_warning_places.py` recorre el código y nombra los
  que no lo llevan; las excepciones, con su motivo, están en su lista `OTHER_LINES`.
- Si accim empieza a usar otro paquete que llama a funciones de accim, su nombre va en `_CALL_BACK`
  (`accim/_stack_level.py`).
- `warn_without_setpoint_hook()`, `resolve_parameter_name()` y
  `rename_legacy_parameter_columns()` ya no tienen el parámetro `stacklevel`.
- `estimate_results_size(simulate=True)` da los avisos de sus hilos cuando estos terminan.
- En las páginas de los cuadernos, el archivo temporal de la celda se escribe `<cell>`: `<cell>:3: UserWarning: ...`.

**A quién le cambia algo**: `warnings.filterwarnings('ignore', module='accim')` ya no esconde los avisos. Se filtran por el
principio de su texto (`message`) o con `warnings.catch_warnings()`. Y se ven más: en un script, uno por cada línea que
llama a accim; en un cuaderno, uno cada vez que se ejecuta la celda.

## 153. Las leyendas largas, los grupos con pocas simulaciones, las zonas con corchetes en el nombre y los resultados vacíos

La entrada de `TODO.md` sobre las figuras del módulo paramétrico tenía tres puntos, y la revisión del apartado 149 dejó otro. Están
hechos los cuatro. No se ha simulado nada: las comprobaciones son con resultados inventados que tienen los nombres y el número de
simulaciones de las páginas `wf1`, `wf2` y `wf4`.

**1. Las leyendas**, con nombres tan largos como los de los modelos de los ejemplos (74 caracteres):

| Figura | Antes | Ahora |
| :--- | :--- | :--- |
| `plot_parametric_distributions()` | la leyenda, sobre las cajas, y los ejes, con el 3 % del ancho de la figura | a la derecha de los paneles (`legend_out=True` por defecto; con `False`, dentro, como antes) |
| `plot_categorical_boxplots()`, y la anterior con `legend_out=True` | según los valores, un error: `left cannot be >= right` | se dibujan |
| Esas dos, `plot_parametric_scatter()`, `plot_parametric_lines()` y `plot_parametric_ecdf()`, con un `figsize` estrecho | la leyenda, sobre los paneles | tiene el sitio que necesita; si es más de la mitad del ancho, va a la derecha de la figura y la imagen es más ancha de lo pedido |
| `plot_parametric_density_2d(kind='kde')` con `hue` | una leyenda dentro de cada panel | una, a la derecha |
| `plot_parametric_radar()` | la leyenda, sobre el nombre de la métrica de arriba | a la derecha |

Las llamadas que ya dibujaban la leyenda fuera dan la misma imagen, píxel a píxel.

**2. Los grupos con pocas simulaciones.** Una densidad necesita tres simulaciones o más que no estén en línea. Con dos, o con la misma
calefacción en todas (0, por ejemplo), seaborn no dibuja nada: el grupo estaba en la leyenda y no en la figura, y si los grupos son números, en ninguna de las
dos. Ahora sus simulaciones se dibujan como puntos, y un mensaje dice qué grupos son.

**3. Las zonas con corchetes en el nombre**, como `OFFICE [A]`. accim tomaba la letra por la unidad. En el módulo paramétrico, la energía de esas zonas se quedaba en
J después de `normalize_outputs()`, sin avisar; la temperatura de una zona `OFFICE [J]` se dividía entre 3,6e6, y `compute_hourly_indicators()` daba la energía 3,6 millones de
veces mayor. `read_csv_outputs()` daba `OFFICE [A]` y `OFFICE [B]` como una sola zona. Ahora la unidad es la de los últimos corchetes, y la letra que va
detrás del nombre de la zona en las tablas de resultados no lo es. `_unit_match()`, en `hourly.py`, es la única lectura de la unidad en el módulo.

**La misma salida de varias zonas en una figura horaria**: `plot_hourly_period()` dibujaba solo la última zona de la lista, sin avisar, y los mapas de calor y la matriz de dispersión daban a todas el mismo nombre.
Ahora el nombre lleva la zona (`BLOCK1:ZONE1: Zone Operative Temperature`).

**`Table` tenía el mismo defecto de los corchetes**, corregido en el punto 163: con zonas `[J]` y `[W]` y sistemas VRF, sumaba la electricidad de una a la otra y la contaba dos veces.

**4. Los resultados sin algún valor** (una simulación que falla, o una salida que solo tienen algunos modelos). `run_clustering()` por objetivos se paraba con un error de
scikit-learn; ahora deja esas filas fuera y avisa de cuántas son. `get_best_compromise_solution()` daba como mejor solución la primera de la tabla si alguna de las del
frente no tenía un objetivo; ahora elige entre las que los tienen todos, y avisa. Las optimizaciones de accim no marcan esas soluciones como óptimas, así que solo
pasaba con frentes de versiones anteriores o marcados por el usuario. Y si fallaban todas las simulaciones de un archivo climático, `plot_best_compromise_solutions()` se paraba
para todos; ahora dibuja los demás, y un mensaje dice cuál no tiene solución.

**Qué hay que repetir**: lo que se calculó con zonas que tienen corchetes en el nombre, las figuras de `plot_hourly_period()` con varias zonas en una lista, y las páginas de `wf1` (las distribuciones y el radar) y de `wf2` (las distribuciones), cuyas figuras
cambian.

## 154. Archivos escritos por accim 1.1.0 y guía de migración

- Los CSV concatenados por accim 1.1.0 (`concatenated_csv_name`) tienen la mitad de la superficie de las zonas. Al leerlos con
  `source_concatenated_csv_filepath`, `Table` daba el doble de kWh/m2 sin avisar. Ahora compara la superficie de cada
  simulación con su archivo eio o con las zonas del modelo de `idf_path`, la corrige y avisa
  (`accim/data/postprocessing/zone_geometry.py`, `correct_concatenated_geometry`).
- Las tablas guardadas con `Table.save()` o `save_session()` de accim 1.1.0 se pueden comparar de nuevo (`Table.__setstate__`), y
  al abrirlas un aviso dice cuáles tienen kWh/m2 que pueden ser el doble de los reales. Sus valores no se tocan.
- `show` pasa al final de los argumentos de `scatter_plot`, `scatter_plot_with_baseline` y `time_plot`.
  `tests/core/test_argument_places.py` compara el lugar de los argumentos de las 258 funciones, clases y métodos públicos de
  accim 1.1.0 con los de ahora: un argumento nuevo va detrás de los que había.
- La sección 9.5 de la guía de migración tiene ahora todos los cambios posteriores a la 1.1.0; nueve estaban en la 9.3 y la 9.4.
  También los resultados que la 1.1.0 daba mal sin avisar y que hay que rehacer: las tablas mensuales tras una segunda ejecución
  en la misma sesión, los casos repetidos, los archivos con salidas de cada timestep, `normalize_outputs()` con temperaturas y
  horas, los kWh/m2 de `Table` sin superficies o con bloques como `B1` y `AB1`, y las fechas de `time_plot()`.

**A quién le cambia algo**: a quien abre con esta versión tablas, sesiones o CSV concatenados de la 1.1.0.

## 155. Los estudios y las optimizaciones después de las correcciones del 31 de diciembre: lo que encontró otra revisión

Otra revisión independiente probó lo que se corrigió la tarde del 31 en el módulo paramétrico, sobre todo lo que pasa cuando se juntan dos
cosas: un estudio interrumpido que se reanuda con otro número de procesos, sesiones unidas que vienen de archivos, simulaciones que fallan en
medio, dos edificios y dos climas, o la carpeta en otro ordenador.

**1. Los kWh/m2 de varios edificios unidos con `merge()` (hay que recalcularlos).** `set_building_floor_area()` solo miraba los modelos de la
sesión. Con dos sesiones de un edificio cada una, la superficie del primero dividía la energía de los dos, sin ningún mensaje: con uno
de 100 m2 y otro de 400 m2, los kWh/m2 del segundo salían cuatro veces más altos. Pasaba lo mismo si solo una de las sesiones tenía su superficie
antes de unirlas, y al cargar resultados de varios edificios en una sesión con el modelo de uno. Ahora busca los modelos de todos los IDF de los
resultados, también en las copias que cada estudio deja junto a ellos. Si falta alguno, un aviso dice cuál, y sus filas no tienen superficie.
`mode='custom'` admite ya las superficies de los edificios cuyo modelo no está. En las figuras horarias, una superficie dada como `{idf: m2}` ya solo vale
para ese edificio, como en `normalize_outputs()`.

**2. La carpeta de un estudio se puede mover o llevar a otro ordenador.** Los resultados guardan la ruta completa de cada simulación. Al moverlos,
las tablas horarias se paraban y aconsejaban volver a simular, y las superficies no encontraban los modelos. Ahora se buscan junto al archivo que
se carga, o junto al punto de control que se reanuda. También se pueden leer en Windows los `.pkl` escritos en Linux, y al revés. Los archivos
climáticos tienen que darse con la misma ruta: con una ruta absoluta de otra carpeta, la reanudación simula todo otra vez.

**3. `run_robustness_analysis()`** perdía todas las simulaciones si fallaba una, o si el problema tenía restricciones. Además, tomaba por un solo clima
dos EPW con el mismo nombre en carpetas distintas (`hoy/Sevilla.epw` y `2050/Sevilla.epw`), y por una sola solución las que tenían la misma
etiqueta. Y en una sesión con un solo modelo simulaba con él las soluciones de los demás edificios de una unión, sin decirlo: ahora es un error que lo
explica. Corregido.

**4. Las salidas que solo se muestran** (`add_outputs`, o `None` en `minimize_outputs`) hacían fallar todas las simulaciones si el modelo no las
tenía. Ahora se añaden al modelo, como besos ya hacía con los objetivos y las restricciones.

**5. Reanudar una optimización en la misma sesión** volvía a optimizar los casos terminados si el modelo no tenía alguna de las salidas del
problema. Es de los cambios de la víspera, que no se han publicado. Corregido.

**6. Unir tres optimizaciones, una de ellas con otras restricciones,** daba un frente que dependía del orden. Ahora cada una conserva el suyo, con un aviso.

**7. `CMAES` con un solo parámetro** se paraba tras la primera generación. Corregido.

**Qué está bien.** Reanudar un estudio paramétrico con otro número de procesos, dos veces, con fallos y con filas repetidas, y una optimización
después de que muera uno de sus procesos, da las mismas tablas que hacerlos de una vez. Con la misma semilla, los 13 algoritmos que admiten dos
objetivos dan la misma tabla con 1 y con 2 procesos.

## 156. `verify_accim_simulation()`: los periodos que cruzan el fin de año, y lo que no veía

**1. El fin de año.** La comprobación 4 (las consignas del EMS frente a las de `compute_setpoints()`) no se hacía si el periodo de simulación
cruzaba el fin de año. Ahora se hace, también en los de varios años. EnergyPlus vuelve a leer el mismo archivo climático desde el 1 de enero, en años
de 365 días, y las medias móviles siguen de un día al siguiente. Medido en siete periodos de 4 a 730 días: la mayor diferencia con las de
EnergyPlus es 1,8e-14 °C. `compute_setpoints()` y `energyplus_running_means()` tienen un argumento nuevo, `number_of_days`.

**2. Decía "mal" de simulaciones que estaban bien.** Con las salidas por defecto, la comprobación 2 (las ventanas) tomaba la temperatura exterior y el
viento de la estación, y los programas leen los de la zona, a su altura. En el modelo de ejemplo, 9 m más alto y con el control de ventilación 2: 294
avisos falsos en una semana de abril en Sevilla. Ahora los calcula como EnergyPlus, con la altura de cada zona que escribe en el archivo `.eio`. Los
modelos de salida no cambian.

**3. Decía "bien" de simulaciones que estaban mal.** Ninguna comprobación miraba si las consignas llegan a los termostatos. La nueva comprobación 7 lo
hace. Medido quitando la línea que escribe la consigna de refrigeración de una zona, en diez días de julio en Golden: la zona llega a 47,1 °C en vez de
20,9 °C en ese momento, y antes no lo decía ninguna. También comprueba las consignas del limitador de la deriva, y la 2, la consigna de ventilación y la
temperatura exterior mínima.

**4. Otras tres cosas que no decía.** Que la simulación no terminó (EnergyPlus se paró por un error): ahora avisa y dice hasta qué hora hay resultados. Que
una zona estuvo fuera de su consigna con su sistema VRF apagado: con los VRF nunca disponibles, una zona llegó a estar 25 K por encima y la función no decía nada. Y
los contadores de horas de cada zona (ocupadas, de confort y de disconfort), que la comprobación 6 ahora compara.

**5. La prueba.** 64 modelos sorteados con EnergyPlus 25.1: ninguno tiene discrepancias, en 1.989.248 valores comparados. Y 21 modelos con un defecto cada uno: antes se
detectaban 8; ahora, 18 (20 si se comprueban con el modelo de `AddAccis()`).

**6. Lo que ninguna comprobación ve**: un horario de ocupación que no es el que se quería, o un termostato que siga otros horarios que los de su zona. Y, si
se comprueba con el modelo cambiado en vez de con el de `AddAccis()`, una tolerancia distinta de la que se quería o un sensor que lea otra zona.

## 157. Los estudios: otro modo HVAC, las combinaciones sin consignas y los nombres de las salidas

Son las tres tareas que dejaron las revisiones del 31 de diciembre. Todas las decisiones son provisionales: están en `notes/decisions.md`.

**1. Un estudio con `hvac_mode` sobre un IDF de salida de `AddAccis()`** da a las zonas la misma ventilación que `modify_accis(building, hvac_mode=...)`. Hasta ahora, el parámetro solo cambiaba su propio valor. Los IDF de salida en climatización completa tienen un `min_outdoor_temp_offset` de 7 K y un `max_wind_speed` de 6 m/s, que sus ventanas, siempre cerradas, no usan. Sus simulaciones en ventilación natural y en modo mixto los conservaban, y las de modo mixto tenían además el control 0, que abre las ventanas del todo. Un año en Sevilla del modelo de ejemplo de dos zonas (ASHRAE 55):

| Desde | A `hvac_mode` | Antes | Ahora | Electricidad del sistema HVAC |
|---|---|---|---|---|
| Climatización completa | 1 | 7 K, 6 m/s, control 0 | 50 K, 50 m/s, control 0 | la misma; alguna ventana abierta 6.511 h en vez de 6.211 |
| Climatización completa | 2 | 7 K, 6 m/s, control 0 | 50 K, 50 m/s, control 4 | 6.463 kWh en vez de 8.389 |
| Ventilación natural | 2 | 50 K, 50 m/s, control 0 | 50 K, 50 m/s, control 4 | 6.463 kWh en vez de 7.707 |

Se conserva lo que dio el usuario, en el modelo o en el estudio, sea cual sea el orden de los parámetros. Las simulaciones en climatización completa no cambian. Para tener los resultados de antes: `min_outdoor_temp_offset=[7]`, `max_wind_speed=[6]` y `ventilation_control=[0]` como parámetros.

**2. Un estudio del modelo personalizado respeta las zonas que ya lo tienen.** Si otra zona del modelo tenía otro estándar, todas pasaban a los coeficientes de ASHRAE 55, y el mensaje decía que no estaban definidos.

**3. Un estándar, una categoría y un modo de confort que no van juntos.** `sampling_full_set()` los deja fuera, pero un plan del usuario o una optimización los simulaban, y EnergyPlus se paraba en cada uno sin decir por qué. Ahora se avisa antes de la primera simulación: cuántas filas, qué combinaciones y qué tiene cada estándar. Esas filas fallan sin lanzar EnergyPlus, y las demás siguen. Si no se puede hacer ninguna, es un `ValueError`. De las 1.748 combinaciones que no están en la tabla (con las categorías 1, 2, 3, 80, 85 y 90), 29 pueden tener consignas y se simulan como antes, con un aviso: 27 del modo de confort 1, solo mientras la temperatura exterior media está fuera de los límites de aplicabilidad, y la categoría 85 de los estándares 9 y 10 en el modo 0.

**4. Los nombres de las salidas, con cualquier combinación de mayúsculas.** Con `'electricity:hvac'` se simulaba todo el estudio y fallaba al final, porque besos busca el nombre exacto. Las columnas conservan el nombre que da el usuario.

**5. `set_parameters()` avisa de tres casos más**: un `heating_setpoint_minimum` y un `cooling_setpoint_maximum` más cerca que el doble de la tolerancia, dos diferencias iguales del factor de apertura, y los valores que un modelo de accim 0.x o 1.0 no puede tener, como `ventilation_control` 4.

**6. El formulario de `AddAccis()`** ya no se para con los modos HVAC 1 y 2 y solo controles del modo mixto. Sigue como la llamada, que no escribe los IDF de ventilación natural y avisa.

## 158. Ctrl+C con el backend de la API, y los archivos que leen los objetos de los modelos

Eran dos entradas de `TODO.md`. Las decisiones son mías y provisionales (`notes/decisions.md`, 1 de enero de 2027).

**Ctrl+C.** Con `run_ep(backend='api', processes=0)`, interrumpir la simulación podía no servir de nada: EnergyPlus llama al código de Python en cada paso de tiempo, y si la interrupción llegaba entre dos de esas llamadas,
se perdía. En un modelo sin programas EMS, que ya no tiene ninguna después del dimensionado, `run_ep()` esperaba a que acabara la simulación en curso. Ahora EnergyPlus se para en el siguiente paso de tiempo (o al acabar el dimensionado, si está en él) y `run_ep()` da el `KeyboardInterrupt`. Con varios procesos, el valor por
defecto, la interrupción esperaba a que acabaran las simulaciones en curso: 16 a 20 s en las pruebas, y ahora 3,2 s como mucho. También en un cuaderno de Jupyter. Los archivos de una simulación anterior se quedan como estaban.

- `accim/sim/energyplus_api/runner.py`: `_ctrl_c_stops()` atiende la señal solo mientras corre EnergyPlus, y solo si el programa no tiene su propia función para ella. Un segundo Ctrl+C hace lo de siempre en Python.
- `accim/sim/energyplus_api/controller.py`: `interrupt()`, y `stop_simulation()` en cuanto una llamada encuentra un error.

**Los archivos con rutas relativas.** `run_ep()` simula copias de los modelos en otra carpeta, y solo buscaba junto al modelo los archivos de los `Schedule:File`. Un modelo con una tabla (`Table:Lookup`, `Table:IndependentVariable`), una ventana
(`Construction:WindowDataFile`), un archivo de sombras (`Schedule:File:Shading`), una máquina ASHRAE 205, una FMU o un complemento de Python con ruta relativa se paraba, y EnergyPlus solo sí lo simula. Ahora se simula, y el CSV es el mismo,
byte a byte, que el de EnergyPlus solo (salvo la máquina ASHRAE 205 con el backend de la API, que se diferencia en 2e-12 como mucho, en términos relativos, igual que antes).

- `accim/sim/schedule_files.py`: la tabla `FILE_FIELDS` (14 tipos de objetos), que ahora usa también la reanudación de los estudios; `missing_files_message()` dice qué archivo falta, qué objeto lo lee y dónde se ha buscado, en el error de `run_ep()` y en
  un aviso al crear un estudio.
- Los estudios tenían el mismo problema si se llamaban desde otra carpeta que la del modelo, y también `print_available_outputs_mod()`. `estimate_results_size(simulate=True)` no podía simular los IDF con acentos en su ruta que tienen estos objetos, y
  daba una estimación.
- En una carpeta con una coma o un acento en la ruta, los archivos de la carpeta actual conservan su ruta relativa en un estudio, con la que EnergyPlus los encuentra.

## 159. La guía y los programas del EMS, comparados paso a paso

Se ha escrito un modelo de lo que la guía dice que decide cada zona (consignas, ventanas y climatización) antes de leer los programas, y se ha comparado con EnergyPlus 25.1 en 87 casos: 578.064 pasos de tiempo de una zona. Los programas hacen lo que
dice su código; lo que no coincidía era la guía. Solo cambian los resultados de los modelos en modo mixto con `heating_setpoint_minimum` o `cooling_setpoint_maximum` (el primer punto).

- **Consigna de ventilación con mínimo o máximo de consignas (provisional, a decidir por el autor)**: en modo mixto, donde la temperatura de confort no está entre las dos consignas del termostato, las ventanas se abren por encima del punto medio de ambas, como con las consignas estáticas. Antes, con la EN 16798-1, categoría II, y su máximo de 26 °C, la temperatura de confort superaba la consigna de refrigeración en 2.928 horas del año en Sevilla y las ventanas casi no se abrían (18 horas como mucho); y con un mínimo por encima de la temperatura de confort se abrían por debajo de la consigna de calefacción, turnándose con ella. En un año en Sevilla, con esa norma y `'rule'`, la electricidad de la climatización pasa de 11.075 a 9.944 kWh con el control de ventilación 0 y de 10.397 a 8.830 con el 4; con AUS Williamson, un mínimo de 20 °C y `'default'`, de 21.622 a 17.074 con el 0 y de 11.542 a 10.143 con el 4. Estos dos argumentos son nuevos en la 1.2.0, así que no cambia ningún resultado publicado. El programa nuevo se llama `ApplyLimitsVST_<zona>`.
- **Aviso nuevo**: con el archivo climático (`epw`), las medias exteriores que calcula el EMS solo empiezan con sus valores en el primer `RunPeriod`. Si el modelo tiene más, los otros empiezan con PMOT (en Sevilla, 25,2 °C en vez de 19,5 el 28 de septiembre, con AUS DeDear). Conviene un modelo por periodo.
- **Tabla completa de consignas**: en la nota, AUS DeDear (14) tiene α = 0,6, y no los pesos de la EN 15251 (en el HTML y en su imagen). La hoja de cálculo de la que salen no está en el repositorio: hay que cambiarla también.
- **Guía, primeros días de la simulación**: las medias exteriores son 0 °C en los días de calentamiento, así que un periodo que empieza en verano arranca con el edificio frío (un 25 % menos de refrigeración el primer día en Sídney y un 13 % en Sevilla). Conviene empezar una semana antes de los días que importan.
- **Guía, `setpoint_accuracy`**: una consigna de refrigeración que no necesita redondeo baja un paso entero (con 10, un límite de 26 °C y 0,1 de tolerancia dan 25,8 °C).
- **Guía, control de ventilación 4 con `'default'`**: con las ventanas abiertas y la zona en su consigna de ventilación o por debajo, el termostato tiene las consignas de ese paso, y no las del último con las ventanas cerradas.
- **Guía, `mixed_mode_control='rule'` y apertura automática**: qué se compara en el primer paso de cada apertura, cuándo se mide el efecto de las ventanas, cómo se cuentan las 24 horas y cómo se guardan los caudales.
- **Guía, normas mexicanas (17 a 20)**: su verano va del 2 de mayo al 22 de octubre, y no depende de `cooling_season_start`.

## 160. Las guías, el registro de cambios y las notas, contrastados con el código

Unos treinta agentes habían cambiado los textos en tres días, cada uno en su parte, y nadie los había leído juntos. Casi todo lo que estaba mal había sido cierto hasta un cambio posterior de esos mismos días.

- **Guía de migración**: los cambios de la 1.2.0 que estaban en los apartados de la 1.0 y la 1.1 (algoritmos de las optimizaciones, `merge()`, `random.seed()`, modelos con objetos `HVACTemplate`) están ahora en el 9.5, que es el que lee quien actualiza.
- **Guía de uso**: qué significan las fechas que cita; que hay dos archivos climáticos de Sevilla con el mismo nombre y otros resultados (18,4 y 20,2 °C de media), y cuál se usa en cada sitio; que la diferencia mínima de temperatura exterior y la velocidad máxima del viento pueden ser 0; que una tolerancia negativa no se rechaza, aunque no debería darse; qué campos abren las ventanas del todo; y lo que tardan ahora los hooks.
- **Ejemplos de los docstrings** de tres módulos del módulo paramétrico: no funcionaban, y la referencia de la API los muestra.
- **En el código**, una línea: `modify_accis()` avisa también de la consigna de ventilación de las zonas con apertura automática cuando vuelve a escribir el código EMS de un modelo de accim 1.0 o 1.1.
- **Notebook `using_addAccis`**: dice que el control de ventilación 4 no se puede cambiar a mano en el IDF; hay que hacerlo con `modify_accis()`.

## 161. Lo que tarda el código del 31 de diciembre, y las copias del modelo en los estudios

El 31 de diciembre cambiaron 103 módulos y nadie había medido si algo iba más lento o gastaba más memoria. Se ha medido contra
la última versión publicada en GitHub y contra accim 1.1.0. Esto ha cambiado:

- **`wrangled_table()` con muchas categorías.** Desde ese día comprueba que las celdas que compara sumen las mismas
  simulaciones, y lo hacía con una tabla de pandas por categoría. Con 500 categorías, `'pivot'` pasó de 0,6 a 3,3 s y
  `'unstack'` de 0,6 a 1,7 s. Ahora tarda 0,7 y 1,0 s, con las mismas tablas y los mismos avisos.
- **El final de los estudios guardados en muchos lotes** (`batch_size`). Desde ese día, al juntar los resultados se volvían
  a leer las firmas de todas las simulaciones del estudio con cada lote. Reanudar 2.048 filas ya hechas, en lotes de 16,
  pasó de 2,3 a 7,3 s. Ahora vuelve a tardar 2,3 s, con las mismas tablas. Sin `batch_size`, que es lo normal, no se notaba.
- **Las copias del modelo en los estudios y las optimizaciones.** No es de ese día: la versión publicada ya lo tenía, porque la
  causa está en besos y en eppy. besos copia el modelo entero antes de cada simulación, y Python pregunta a cada objeto
  si tiene un método propio para copiarse (`__deepcopy__`). eppy tomaba ese nombre por el de un campo y lo buscaba entre
  todos los del objeto, 10.001 en un `Schedule:Compact`. Copiar el modelo de ejemplo con el ACCIS llevaba 4,3 s y ahora
  0,3 s. `merge()` de dos estudios, que copia las dos sesiones con sus modelos, pasa de 4,4 a 0,3 s.

| Además de EnergyPlus, con el modelo de ejemplo | Antes | Ahora |
| :--- | ---: | ---: |
| Cada fila de un estudio paramétrico | 6,0 a 8,2 s | 3,4 a 3,5 s |
| Cada evaluación de una optimización | 6,3 s | 1,6 s |

**A quién le cambia algo**: a nadie en los resultados. El IDF de cada copia es el mismo, byte a byte. El proceso de un
estudio ocupa de 60 a 100 MB más (un 10 %), porque las copias anteriores tardan algo más en liberarse, y no crece con las filas.

**Para quien mantiene accim**: la clase `EpBunch` de eppy recibe `__deepcopy__ = None` en `accim/_besos_compat.py`
(`_patch_copies_of_models()`), con los demás parches de besos. Es una decisión provisional (`notes/decisions.md`): para
deshacerla basta con quitar esa función, su llamada y su test.

## 162. La media móvil exterior de EnergyPlus 9.5 y anteriores, y las consignas que una zona no sigue

**La media móvil de la EN 16798-1 está mal en EnergyPlus hasta la versión 9.5.** La norma da un peso de 0,2 a la temperatura media del día anterior y de 0,8 a la media móvil de ese día; EnergyPlus los tenía al revés, así que su media es casi la temperatura del día anterior. Lo corrigieron en la 9.6. Es un error de EnergyPlus, no de accim, y ha estado en todas las versiones de accim.

- **A quién afecta**: a los modelos de EnergyPlus 9.1 a 9.5 (DesignBuilder 7 exporta modelos de la 9.4) con INT EN16798 (1), con JPN Rijal y JPN Aqilah2025 (3 y 23) si no se da `epw`, y con el modelo personalizado con `custom_outdoor_metric='rmot'`. Las medias de las demás normas están bien en todas las versiones.
- **Cuánto**: en un año del modelo de ejemplo (categoría II), la temperatura de confort se aparta 0,4 K de media de la de la norma en Sevilla y en Londres, y 1,7 K como máximo. La electricidad cambia mucho menos, porque los días más cálidos y los más fríos se compensan: 8.688 kWh en lugar de 8.706 con aire acondicionado en Sevilla y 5.762 en lugar de 5.734 en modo mixto; 5.700 en lugar de 5.705 y 2.913 en lugar de 2.962 en Londres.
- **Qué hace accim**: lo avisa en `AddAccis()`, en `modify_accis()` y en los estudios, y la comprobación 4 de `verify_accim_simulation()` dice que las diferencias son de EnergyPlus. Los resultados no cambian.
- **Cómo tener las consignas de la norma**: actualizar el modelo a EnergyPlus 9.6 o posterior (`accim.utils.update_idf_version()`), que es lo recomendado, o usar el modelo personalizado con los coeficientes de la EN 16798-1, `custom_outdoor_metric='rmot_alpha'` y `epw`. El ejemplo está en la página de solución de problemas.

**Las zonas con termostatos de confort térmico (Fanger)** siguen consignas del PMV. `modify_accis()` y los estudios les daban una norma, una categoría, un límite o el limitador de la deriva sin decir nada, aunque eso solo cambia las salidas de accim y no la calefacción ni la refrigeración. Ahora hay un aviso con los nombres de las zonas y de sus termostatos.

## 163. `Table` y las tablas horarias, contrastadas con los archivos ESO de EnergyPlus

(Comprobado con el paquete publicado: todos estos errores están también en accim 1.1.0, salvo los de tres clases de ficheros, que 1.1.0 no lee bien por otras causas: los que tienen las fechas del comienzo, con los que se para si son ISO 8601 y da la hora -1 con el formato habitual; aquellos cuyas salidas tienen un horario propio; y los de `source_frequency='timestep'`.)

- **Las medias de los totales de energía de `Table` eran la mitad.** `Total Energy Demand` y `Total Energy Consumption`, en su columna `(mean)` de bloque y de edificio, promediaban las columnas de refrigeración y calefacción en vez de las zonas. Las sumas no cambian.
- **Los totales solo suman lo que les corresponde**: la carga total de las baterías y la electricidad de las unidades exteriores de accim. Con `output_type='detailed'` y `standard_outputs=False`, la demanda salía doble.
- **El consumo de las unidades VRF con nombres que no son los de accim** estaba en J aunque dijera kWh, en los valores de bloque y de edificio.
- **La energía que no se divide por ninguna superficie dice `(kWh)`** en el nombre de su columna, y no `(kWh/m2)`. Quien busque esas columnas por su nombre completo tiene que cambiarlo.
- **Zonas con multiplicador**: la energía de los equipos terminales, radiadores, calefactores y bombas de calor es la de una zona, como ya lo era la de las baterías.
- **Una zona con dos baterías de un mismo tipo tiene una sola columna**, con la suma. Antes tenía dos con el mismo nombre, y `wrangled_table()` se paraba.
- **Modelos con SpaceLists**: los valores del edificio son los de las zonas ocupadas, como los de los bloques, salvo la energía, que es la de todos los sistemas.
- **Ficheros con las fechas del comienzo de cada intervalo** (`OutputControl:Timestamp`): los valores de los meses y de los periodos se leen en su último día, que es donde EnergyPlus los escribe, y las horas de las tablas son las mismas que con los demás ficheros (la primera de cada día salía como -1). Sin el fichero `.eio` al lado, los días de diseño se sumaban al periodo de simulación, y también en los ficheros del punto siguiente.
- **Ficheros ESO cuyas salidas tienen todas un horario propio** (`Schedule Name`) que deja fuera días enteros: `read_eso_using_readvarseso()` y `get_hourly_df(file_source='eso')` solo daban las filas posteriores al último hueco, sin avisar (30 de las 80 horas de un ejemplo de diez días con un fin de semana). Con el CSV que ReadVarsESO escribe de un fichero así, `Table` sumaba los días de diseño.
- **Zonas con corchetes en el nombre, como `Office [A]`, en `Table`**: tomaba la letra por la unidad de la columna. Con zonas `[J]` y `[W]` y sistemas VRF, sumaba la electricidad de una a la otra y dividía entre 1.000 las temperaturas de `[W]`, sin avisar. El consumo del edificio salía doble (5,92 kWh/m2 en vez de 2,96 en el modelo de ejemplo con sus zonas llamadas así; también en accim 1.1.0). Con cualquier letra, las salidas de las consignas basadas en el PMV y las opcionales, que 1.1.0 no tiene, se quedaban sin valores de bloque ni de edificio. La unidad es ahora la de los últimos corchetes. Las simulaciones no cambian: basta con repetir las tablas de esos modelos.
- **Zonas cuyo nombre está dentro del de las salidas** (`N`, o `NE`, que está en `Zone`; con `block_zone_hierarchy`): se encontraban ahí. `Table` se paraba con un `KeyError` (`N` y `S`, `NE` y `SE`, `NO` y `SO`), no daba las medias de temperatura (`NE` y `NW`) o daba un consumo 3.600 veces mayor (`J` y `W`). Con bloques y zonas de una letra (`A:B` y `B:N`), la superficie de una zona podía ir a otra. Todo ello también en accim 1.1.0. Ahora la zona se busca donde el nombre de la columna la tiene: la clave de las salidas de EnergyPlus y el final de las del EMS.
- **Ficheros con salidas de cada paso de los sistemas** (frecuencia `Detailed`): la energía de las tablas hechas con `source_frequency='timestep'` salía demasiado baja, porque esos pasos se contaban como pasos de tiempo.

## 164. La disponibilidad de las unidades interiores VRF y de las cargas ideales del modelo

`existing_hvac_availability_schedule` pone un horario de disponibilidad (`'On 24/7'`, por ejemplo) a los sistemas de climatización que ya tiene el modelo (`ex_ac` y `ex_mm`). **No llegaba a cuatro objetos**, porque EnergyPlus da otro nombre a ese campo en ellos: las unidades interiores de los sistemas VRF del modelo, sus baterías de calefacción, y la calefacción y la refrigeración de las cargas ideales (`ZoneHVAC:IdealLoadsAirSystem`; las de los modelos de DesignBuilder tienen un horario para cada una). Se quedaban con su propio horario, así que se apagaban a las horas en que vale 0, aunque se hubiera pedido `'On 24/7'`. Pasaba también en accim 1.0.0 y 1.1.0.

- **Ahora** se les pone el horario como a los demás, y el aviso de los sistemas que pueden no estar disponibles los cuenta. Si las cargas ideales no tienen horario propio para la calefacción o para la refrigeración, esos campos siguen vacíos.
- **Cuánto cambia**: en dos semanas de julio del ejemplo de VRF de EnergyPlus (Chicago), con sus unidades encendidas de 8 a 18 h, 867 kWh en lugar de 577, y 39 horas de zona más de 0,5 K por encima de la consigna en lugar de 94.
- **A quién afecta**: a quien haya usado ese argumento en modelos con VRF propio o con cargas ideales cuyos horarios no valgan siempre 1. Hay que repetir esas simulaciones.

## 165. Revisión independiente: las figuras, los archivos de accim 1.1.0 y la interrupción de la API

Tres bloques de cambios que solo habían leído sus autores, leídos otra vez y probados con resultados inventados, con archivos escritos por la versión publicada y con simulaciones de uno o dos días. Las decisiones son provisionales: están en `notes/decisions.md`.

- **`correct_concatenated_geometry()`** (`accim/data/postprocessing/zone_geometry.py`): argumento nuevo `idf_path`. Si el CSV concatenado tiene simulaciones de varios modelos, lo que dice el modelo de `idf_path` de las de otro nombre solo cuenta si coincide con lo encontrado para alguna otra. Un segundo edificio con los mismos nombres de zonas y la mitad de superficie tenía sus superficies dobladas (19,17 Wh/m2 en lugar de 38,33).
- **`Table(source_concatenated_csv_filepath=...)`**: un archivo guardado con `;` y comas decimales da un error que lo dice, en lugar de uno de pandas (`KeyError: 'count'`, por ejemplo).
- **`load_session()`**: el aviso de las tablas de accim 1.1.0 ve también las que están en listas, tuplas y diccionarios.
- **`plot_parametric_distributions()`, `plot_parametric_radar()`, `plot_hourly_scatter()` y `plot_hourly_lines()`**: sus leyendas tienen también los grupos cuyos nombres empiezan por `_`. Con `legend_out=False` y varios paneles, los siguientes ya no tapan parte de la leyenda.
- **`accim/sim/schedule_files.py`**: las rutas con tildes que accim da a los modelos se guardan con las letras que abre EnergyPlus: las de la página de códigos de Windows, o UTF-8 en Linux y macOS (`_text_in_a_model()`). En una carpeta `Škoda ž`, EnergyPlus por sí solo y los estudios llamados desde otra carpeta no encontraban los archivos (`run_ep()`, que los copia, sí), y en `5 €` no se podía guardar el modelo.
- **Plugins de Python en una carpeta con tildes** (`_encoding_of_the_plugins()`): en Windows, EnergyPlus 9.4 y 9.6 toman esas carpetas en UTF-8, y 25.1, 25.2 y 26.2 en la página de códigos. Antes no se le daban, y paraba con `No module named '...'`.

## 166. Un usuario nuevo, solo con la guía

Un agente hizo siete casos completos con EnergyPlus 25.1 escribiendo cada script solo con lo que dicen la guía y los docstrings, y apuntó dónde se quedaba sin respuesta.

- **Una consigna del aPMV que ningún PMV alcanza (`apply_apmv_setpoints()`)**: el aPMV no llega nunca a 1/λ. Quien daba 100 como consigna de refrigeración, para dejar una zona sin refrigerar, obtenía con el λ de 0,4 de las zonas que faltan en el diccionario una consigna de PMV de -2,56: la zona se quedaba a 19 °C en junio, en Sevilla. Ahora hay un aviso, que dice qué dar (consignas de -100 y 100 con coeficientes de 0). Los resultados no cambian.
- **Modelo de confort propio (99)**: aviso si el desplazamiento de la consigna de calefacción es positivo o el de refrigeración negativo, o si son iguales. Con el signo cambiado, EnergyPlus se paraba con un error del termostato que no nombra el argumento.
- **`vrf_availability_schedule`**: si el modelo no tiene ese horario, `AddAccis()` se para y lo dice. Antes lo escribía en los IDF, y EnergyPlus se paraba con ellos.
- **`set_pmv_input_parameters()`**: un texto que no es un número (`'0,1'`) o una lista es un error; antes se escribía en el horario.
- **Temporada de refrigeración de las consignas del PMV**: se comprueba como en `AddAccis()`. Y los enteros de numpy (`np.arange(...)`) valen como día del año en todas las funciones, que los rechazaban.
- **`run_ep()`** avisa si no hay nada que simular, y por qué.
- **Mensajes** que no nombraban el argumento: once, entre ellos los de `min_outdoor_temp_offset='7 K'`, un EPW que no existe o que no lo es, y `processes='2'`.
- **Guía**: cómo simular unos días, cómo comparar con las consignas que tenía el modelo, qué es cada columna de energía, cómo llevar la tabla a una hoja de cálculo con otros nombres, un ejemplo de las consignas del SET, y cómo cargar otro día los resultados de un estudio.
- **`Table` con modelos que tienen circuitos de aire**: se paraba en la carpeta de sus resultados por los ficheros `...Ssz.csv` y `...Spsz.csv` (el dimensionado de los sistemas), que ahora no lee, y que `remove_files()` borra. Y la media de `Total Energy Demand` seguía saliendo a la mitad en esos modelos, porque la batería de frío y la de calor de cada climatizadora tienen nombres distintos y contaban por separado.

## 167. Un aviso si los días de diseño del modelo son más suaves que el fichero climático

EnergyPlus dimensiona los sistemas HVAC con los días de diseño del IDF (`SizingPeriod:DesignDay`), sea cual sea el fichero climático. accim simula un IDF con muchos ficheros: si uno es mucho más cálido que los días de diseño, los sistemas pueden quedarse pequeños, y hasta ahora solo lo decía la guía. La decisión es provisional: está en `notes/decisions.md`.

**1. Un aviso antes de simular**, `DesignDaysWarning` (`accim/sim/design_days.py`), una vez por llamada, en `run_ep()`, `run_parametric_simulation()`, `run_optimisation()` y `run_robustness_analysis()`, y en `AddAccis()` si recibe el fichero climático (`epw`). Dice qué IDF, con qué ficheros, sus temperaturas, qué puede pasar y qué hacer. No se repite en la misma sesión para el mismo modelo y fichero.

**2. Compara temperaturas, no distancias.** Avisa si el día de diseño más cálido está más de 3 K por debajo de la temperatura que el fichero supera en el 0,4 % de sus horas, o si el más frío está más de 6 K por encima de la que no alcanza ese mismo 0,4 %. El frío no cuenta en los sistemas VRF, cuya calefacción tiene la capacidad de su refrigeración. No avisa de los IDF sin días de diseño, sin sistemas autodimensionados o solo con ventilación natural.

**3. Por qué importa.** Las cuatro semanas más cálidas de Sevilla, con el modelo de ejemplo (días de diseño de Madrid, 38,2 °C) → con las temperaturas del fichero en los días de diseño; horas a más de 0,5 K por encima de la consigna, de 480 ocupadas:

| El 0,4 % de las horas supera | VRF, EN 16798-1, modo de confort 1 | Equipos compactos, consignas fijas |
|---|---|---|
| 39,0 °C (actual) | 0 → 0 h; 965 → 968 kWh | 20 → 16 h; 1.106 → 1.107 kWh |
| 41,3 °C (2050) | 42 → 0 h; 1.286 → 1.850 kWh | 66 → 40 h; 1.314 → 1.322 kWh |
| 43,3 °C (2080) | 74 → 0 h; 1.539 → 2.207 kWh | 107 → 48 h; 1.469 → 1.487 kWh |

Los modos de confort 1 y 2 son los más sensibles: fuera de los límites de aplicabilidad tienen consignas fijas, y la media de un día de diseño suave está dentro, así que el sistema se dimensiona con una consigna más alta.

**4. Qué hacer.** Para otro sitio, los objetos `SizingPeriod:DesignDay` y `Site:Location` de su fichero `.ddy`, con un IDF por sitio. Para el mismo sitio en el futuro, la temperatura que da el aviso (campo *Maximum Dry-Bulb Temperature*), o ignorar el aviso si el estudio es de los sistemas dimensionados para el clima de hoy: `warnings.filterwarnings('ignore', category=DesignDaysWarning)`.

Ningún resultado cambia. La oficina de la sección 4.2 de la guía (544 horas) es con el modo de confort 2, y ahora la guía lo dice.

## 168. Fallos puestos a propósito en el código: cuáles detectan los tests de GitHub, y los modelos de EnergyPlus 9.1 a 9.3

GitHub ejecuta los tests sin EnergyPlus y, por tanto, sin su archivo IDD. Los que leen un modelo (445) se saltan allí, y los 981 que necesitan EnergyPlus quedan fuera. Para saber qué dejan pasar los demás, se probaron 413 fallos pequeños en los 36 módulos que deciden los resultados: un signo, `<` en vez de `<=`, una unidad, un valor por defecto, una variable por otra.

**Un defecto real, corregido: los modelos de EnergyPlus 9.1, 9.2 y 9.3.** `add_accis_to_idf()`, `AddAccis()`, las consignas basadas en el PMV y los estudios paramétricos se paraban con `KeyError: 'OUTPUTCONTROL:FILES'` con cualquiera de ellos, aunque están en los requisitos. Ese objeto, con el que accim pide el archivo CSV, existe desde la 9.4. Ahora se omite en las versiones que no lo tienen, y el texto que imprime accim lo dice. Se vio con el archivo IDD de la 9.2: no se ha hecho ninguna simulación con esas versiones, que no están en este ordenador.

- `accim/sim/outputs.py` (`add_output_control_files()`), `accim/sim/pmv_index.py` (`_add_outputs()`) y `accim/parametric_and_optimisation/idf_outputs.py` (`_ensure_output_control_files_for_building()`).

**Lo que detectan los tests de GitHub**: 208 de los 413 fallos. Otros 102 están en líneas que allí no ejecuta ningún test, 33 pasan todos los tests que ejecutan sus líneas, y 70 pasan los 40 primeros como máximo (no se probaron los demás). Los peores casos son los módulos de `accim/sim/hvac` (ninguno detectado de 60), `design_days.py` (ninguno de 9), `verification.py` (3 de 13) y `pmv_index.py` (7 de 20).

**Los tests nuevos**: 161 casos sin EnergyPlus, en 15 archivos. Leen los modelos con el archivo IDD de la 9.2 que trae eppy (`tests/core/_eppy_idd.py`) y ejecutan el EMS completo con el intérprete de Erl de accim (`tests/core/_accis_run.py`). Así comprueban lo que reciben los termostatos y las ventanas, con valores calculados a mano a partir de las normas. Todavía no se han ejecutado en GitHub ni con Python 3.9. Con los de `accim/sim/hvac` se detectan 59 de sus 60 fallos. Los de los demás módulos no se han probado con los fallos.

## 169. Los estudios: cómo se interrumpen, qué archivos son de resultados y qué se avisa antes de simular

Son cosas pequeñas que dejaron las revisiones. Todas las decisiones son provisionales: están en `notes/decisions.md`.

**1. Interrumpir un estudio lo termina en segundos.** Con el botón de un notebook o con `Ctrl+C`, EnergyPlus se cierra y las simulaciones que esperaban no empiezan. Hasta ahora, en Windows, un estudio con un solo proceso esperaba a que acabara la simulación en curso, y uno con varios procesos, a que acabaran todas las de su lote, cuyos resultados se perdían.

| Estudio (un año, modelo de ejemplo, EnergyPlus 25.1) | Antes | Ahora |
|---|---|---|
| Paramétrico, 1 proceso | 46,8 s | 0,5 s |
| Paramétrico, 2 procesos | todas las simulaciones del lote | 2,5 s |
| Optimización, 2 procesos | no medido | 2,7 s |

Los resultados del lote en curso se pierden, como antes: `batch_size` con `checkpoint_every_batch=True` conserva los de los lotes terminados. `stop_at_first_failure=True` con varios procesos también termina las demás: hasta ahora seguían todas en segundo plano después del error.

**2. Un archivo que no es un checkpoint ya no se pierde.** Si la ruta de `resume_from_checkpoint` era la de una tabla de resultados o la del checkpoint de una optimización, el estudio paramétrico empezaba de cero y escribía encima. Ahora es un `ValueError` antes de la primera simulación.

**3. Un estudio sigue en otra carpeta o en otro ordenador.** `resume_from_checkpoint` reconoce un archivo climático por su nombre y su contenido, no por su ruta, también en las optimizaciones. Los resultados llevan las rutas de la llamada. Los checkpoints que ya existen siguen valiendo.

**4. Los archivos de la carpeta de un estudio.** `load_outputs_parametric()`, `load_outputs_optimisation()` y las comparaciones dicen qué es un archivo que no es de resultados (un checkpoint, su `.meta.json`, un resumen o una sesión) y qué usar en su lugar. Las comparaciones por carpeta los dejan fuera: se paraban en cualquier carpeta con un checkpoint.

**5. Los resultados de un archivo CSV, que no dice cuáles de sus columnas son parámetros.**

- `parameters_names` basta. Antes se ignoraba sin `outputs_names`.
- Sin nombres, las tablas horarias de un estudio paramétrico tienen los parámetros de accim, y un aviso dice qué columnas dejan fuera.
- Sin nombres, las tablas mensuales de una optimización sumaban los parámetros y los objetivos anuales como si fueran valores horarios: una `category` de 80 era 3.840 en dos días. Ahora los conservan.
- Las figuras y los análisis que necesitan los nombres los piden con un `ValueError`.
- Las fechas de una tabla horaria cargada con `hourly_csv_path` son fechas, y no textos con los que las tablas de días y meses se paraban.

**6. Consignas que se cruzan en el termostato.** Las dos consignas estáticas de JPN Aqilah 2025 y de INT Sun2026 SET tienen que estar separadas más del doble de la tolerancia. Con 24 y 24,2 °C y 0,1 K, EnergyPlus se paraba. Ahora es un `ValueError` de `AddAccis()`, de `modify_accis()` y del formulario, con las dos temperaturas que tendría el termostato, y un aviso de `set_parameters()`. Lo mismo ocurre con `heating_setpoint_minimum` y `cooling_setpoint_maximum` cuando sus decimales se cruzan (20 y 20,2 °C).

**7. Más avisos antes de simular un estudio**: las ventanas desproporcionadas en las zonas que reciben la apertura automática, un `custom_slope` solo con los límites del modelo ya cruzados, y el estándar 11 en modo de confort 0 con un modelo de accim 0.x, que no tiene consignas.

**8. `AddAccis()` avisa de un valor de una lista que nada de la llamada tiene**, como la categoría 0 de `category=[0, 1]` con EN 16798. No avisa de los que solo tienen algunos de los estándares de la llamada, porque es lo habitual: pasa en 18 de las 35 llamadas de la guía, el README y los notebooks. Los IDF de salida no cambian.

**9. Los parámetros que escriben varios valores.** `sampling_full_set()` solo ponía el primero en el plan, sin decirlo, y `sampling_sobol()` y las tablas horarias se paraban. Además, accim ya no usa lo que besos 2 va a quitar (`Problem.inputs` y `Parameter.name`).

Comprobado con EnergyPlus 25.1 y con pruebas que fallan sin los cambios. No comprobado: Linux, y Python 3.9 (solo su gramática).

## 170. El módulo paramétrico después de juntar el trabajo de cinco agentes: lo que se cruza (2027-01-01)

Cada cambio del día en los estudios se había probado por separado. Esta revisión ha probado lo que pasa cuando se encuentran dos de ellos. No cambia ningún resultado que estuviera bien.

- `accim/parametric_and_optimisation/utils.py` (`first_column_with()`), `plotting.py` y `analysis.py`: los estudios admiten desde hoy los nombres de las salidas en mayúsculas o minúsculas, y las columnas de los resultados conservan el nombre que escribe el usuario, pero cinco sitios seguían buscando «Heating:Electricity» tal cual. Con `'heating:electricity'`, `plot_pareto_front()` no dibujaba nada, `plot_pairwise_scatter_matrix()` salía sin colores y `run_robustness_analysis()` daba su tabla sin la energía total ni la figura, sin decir nada.
- `accim/parametric_and_optimisation/checkpoints.py`: si se movía la carpeta de un estudio cuyos modelos leen archivos (el CSV de un `Schedule:File`, por ejemplo), al reanudarlo se volvía a simular todo. Ahora esos archivos se comparan por su nombre y su contenido, no por la carpeta en la que están. Se perdía tiempo; los resultados eran los mismos.
- `accim/parametric_and_optimisation/analysis.py`: si hay simulaciones fallidas, el error de `run_sensitivity_analysis()` dice ahora cuál es el de la primera y qué hacer si sus valores no casan entre sí (un plan con otros rangos), porque al reanudar el estudio volverían a fallar.

## 171. Dos correcciones en las tablas de `Table`

- **La media de `Total Energy Demand` del edificio seguía siendo la mitad con las baterías cuyo nombre no tiene el de una zona** (`SPLIT GN1 COOLING COIL` y `SPLIT GN1 HEATING COIL`, o las de las zonas con acentos): cada batería contaba como una zona. Ahora las dos de un equipo cuentan como una.
- **`format_table(type_of_table='custom')` toma cada columna una sola vez**: si su nombre tenía varios de los textos de `custom_cols`, o era una de las que la tabla tiene siempre (`Hour`, con el texto `'hour'`), salía dos veces y `wrangled_table()` se paraba con un error de pandas.

## 172. Límites de las consignas, limitador de la deriva y comprobación 2, en otra revisión independiente

Con EnergyPlus 25.1. Solo cambian los resultados de modelos con `heating_setpoint_minimum` o `drift_mode` en modo mixto o en ventilación natural. Las decisiones son provisionales (`notes/decisions.md`, 1 de enero de 2027).

- **Ventanas en las horas sin refrigeración**: en el modo de confort 1 de la EN 16798-1 y la ASHRAE 55, de 7 a 15 h fuera de los límites, la consigna de refrigeración es 50 °C. Con un mínimo de 22,4 °C o más, `ApplyLimitsVST_<zona>` ponía la consigna de ventilación a mitad de camino: 36,55 °C con un mínimo de 23 °C, con las ventanas cerradas y la zona a 35,3 °C. Ahora son 2,5 °C por encima de la consigna de calefacción. En enero y febrero en Sevilla (control 4), las horas por encima de 27 °C pasan de 69,7 y 66,0 a 5,2 y 0,0, y el consumo de 237 a 198 kWh.
- **Limitador de la deriva con `'window'`**: las consignas del termostato podían cruzarse, y EnergyPlus se paraba (el 27 de septiembre, en un año en Sevilla en modo mixto con los valores por defecto). Ahora las dos toman el punto medio de lo que queda.
- **Ventanas con el limitador de la deriva**: siguen a las consignas que aplica, como con el mínimo y el máximo. Con `'window'` se abrían por debajo de la consigna de calefacción en 13.536 de los 18.720 pasos de tiempo ocupados de un año: 5.931 kWh, y ahora 5.695. Con `'rate'` no cambia nada en los dos casos simulados.
- **Aviso de los límites de las consignas**: mira además el primero de los días de diseño repetidos, los días de diseño que el propio modelo simula, los días de calentamiento (EnergyPlus da una media exterior de 0 °C, también en julio) y los periodos que pasan de fin de año. En todos ellos EnergyPlus se paraba sin que `AddAccis()` avisara.
- **`verify_accim_simulation()`**: la comprobación 2 conoce ya `ApplyLimitsVST_<zona>`. Sin él, no decía nada.

## 173. `Ctrl+C` y las leyendas con Python 3.9, y los puntos sobre las cajas

Los dos primeros los encontraron los tests de GitHub.

- **Interrumpir un estudio con Python 3.9 o 3.10 en Windows** podía esperar a que acabara la simulación en curso, si la interrupción llegaba justo al final de una de las esperas de 0,5 s: Python seguía esperando con un tiempo negativo, que Windows toma por uno de 49 días. Ahora tarda 0,5 s como mucho (`accim/_interruption.py`).
- **Los nombres que empiezan por `_` en las leyendas con matplotlib 3.9**, la última versión para Python 3.9: faltaban en las seis figuras del módulo paramétrico cuyos grupos dibuja seaborn (`plot_categorical_boxplots()`, `plot_parametric_scatter()`, `plot_parametric_lines()`, `plot_parametric_distributions()`, `plot_parametric_ecdf()` y `plot_parametric_density_2d()`).
- **Los puntos de `plot_categorical_boxplots()` y de `plot_parametric_distributions(show_points=True)`**, y las marcas de `highlight_dict`, salían al lado de su caja si cada grupo tenía su propio subgráfico o su propia marca del eje (con la misma columna en `hue` y en `col`, por ejemplo). Ahora caen encima.
