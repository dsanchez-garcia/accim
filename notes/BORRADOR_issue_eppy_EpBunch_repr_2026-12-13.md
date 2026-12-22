---
title: Draft of an issue for eppy — the time that EpBunch.__repr__ takes with the units of the fields
type: draft
tags: [eppy, idf-writer, performance]
created: 2026-12-13
---

# Draft of an issue for eppy: the time that `EpBunch.__repr__` takes with the units of the fields

> **No se envía.** El 22/12/2026 el autor decidió no avisar a eppy ("no vamos a contactar": `notes/decisions.md`, la
> decisión de ese día), y la entrada salió de `TODO.md`. El borrador se conserva como registro de lo medido el
> 13/12/2026; lo que sigue es el texto de entonces.
>
> **Para el autor.** Borrador del issue que el autor decidió enviar el 13/12/2026 (`notes/decisions.md`, los
> veredictos de ese día; la entrada de `TODO.md` sobre el aviso a eppy): lo publica el autor, si lo ve oportuno, en el
> repositorio de eppy (santoshphilip/eppy). El texto del issue está en inglés, listo para pegar, entre las dos líneas
> horizontales. Lo redactó Claude Code (Claude Fable 5.2). Qué está comprobado y qué no:
>
> - **Leído en las fuentes** de eppy 0.6.7 (`eppy/bunch_subclass.py`, el 13/12/2026): las líneas de `__repr__`,
>   `ip_str`, `getunits`, `getfieldidd_item` y `getfieldidd` que se citan.
> - **Medido el 13/12/2026** en el servidor (Windows 11, Python 3.14.3, el IDD de EnergyPlus 25.1), con el script del
>   issue: 1,0 ms con eppy 0.5.69 y 733 ms con eppy 0.6.7 para un objeto `Schedule:Compact` de 6 campos, y 1,0 ms con
>   eppy 0.6.7 y la línea que se sugiere, con el mismo texto (también para un objeto `Zone`, que tiene unidades).
> - **Medido el 9/12/2026** (`DEVLOG.md`): los 18 a 25 s de `saveas` del modelo de ejemplo con el ACCIS y las
>   consignas del SET, frente a 0,07 s con eppy 0.5.69.
> - **No comprobado para este borrador**: las versiones 0.6.1 a 0.6.6 (las notas del 9/12/2026 dicen que hacen lo
>   mismo; aquí solo se ha medido la 0.6.7, que es la última publicada en PyPI el 13/12/2026), ni otros sistemas
>   operativos o versiones de Python.
> - **Buscado el 13/12/2026** en los issues y pull requests del repositorio de eppy ("getunits", "repr slow",
>   "Schedule:Compact slow", "saveas slow units", "performance", "speed", y los últimos hasta el 475): no hay ninguno
>   sobre esto. Las unidades en los comentarios vienen del issue santoshphilip/eppy#463 ("print units in the eppy
>   print outs", cerrado el 8/8/2026). Conviene repetir la búsqueda antes de publicarlo.
> - accim no depende de la respuesta: desde el 9/12/2026 escribe sus modelos con la tabla de las unidades
>   (`accim.sim.accis.units_from_table`), que da los mismos archivos. Si eppy lo corrige, la tabla se queda para las
>   versiones sin el arreglo y la documentación dirá desde cuál no hace falta.

---

**Title:** `EpBunch.__repr__` looks up the units of every field of the IDD object: 0.7 s to print or save each
`Schedule:Compact` object (eppy 0.6.7)

**Versions:** eppy 0.6.7 (not in eppy 0.5.69), Python 3.14.3, Windows 11, the IDD of EnergyPlus 25.1.

### Summary

Since the comments of the fields have their units (#463), writing an object (`str(obj)`, and so `idf.saveas()`,
`idf.idfstr()` and `idf.printidf()`) asks for the units of every field of the IDD object, not only of the fields that
the object has, and finds each one with a search in the list of the names of the fields. The time to write an object
grows with the square of the number of fields of its IDD object, whatever the number of fields of the object itself.

`Schedule:Compact` has 10,000 fields in the IDD of EnergyPlus 25.1, so a `Schedule:Compact` object of 6 fields takes
about 0.7 s to write, against 1 ms with eppy 0.5.69. Saving one of our models, with the schedules that accim adds to
it, took 18 to 25 s with eppy 0.6.7 and 0.07 s with eppy 0.5.69; the files are the same but for the units.

### To reproduce

```python
import time
from io import StringIO

from eppy.modeleditor import IDF

IDF.setiddname("C:/EnergyPlusV25-1-0/Energy+.idd")
idf = IDF(StringIO("Version, 25.1;\n"))
schedule = idf.newidfobject(
    "Schedule:Compact", Name="On", Schedule_Type_Limits_Name="Any Number",
    Field_1="Through: 12/31", Field_2="For: AllDays", Field_3="Until: 24:00", Field_4="1",
)
start = time.perf_counter()
text = str(schedule)
elapsed = time.perf_counter() - start
print(len(schedule.objls) - 1, "fields in the IDD object;", round(elapsed * 1000, 1), "ms")
```

| eppy | Fields of the IDD object | `str(schedule)` |
|---|---|---|
| 0.5.69 | 10000 | 1.0 ms |
| 0.6.7 | 10000 | 733 ms |

### Cause

In `EpBunch.__repr__` (`eppy/bunch_subclass.py`, eppy 0.6.7):

```python
justcomments = [comm.replace("_", " ") for comm in self.objls]
units = [self.getunits(comm) for comm in self.objls]
```

`self.objls` has the names of all the fields of the IDD object. `getunits` calls `getfieldidd_item`, which calls
`getfieldidd`, which finds the field with `bch.objls.index(fieldname)`: 10,000 searches in a list of 10,000 names for
each `Schedule:Compact` object. Only the comments of the fields that the object has are used afterwards
(`zip(lines[1:], comments[1:])`). `EpBunch.ip_str` has the same two lines.

### A possible fix

The units of the fields that the object has only:

```python
units = [self.getunits(comm) for comm in self.objls[: len(self.obj)]]
```

With that line in `__repr__`, the script above writes the same text in 1.0 ms with eppy 0.6.7 (and a `Zone` object,
which has units in some of its fields, has the same text too). Reading the units by the position of each field
(`self.objidd[i]`) instead of by its name would avoid the searches altogether.

---
