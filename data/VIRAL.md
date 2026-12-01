# Departamento de Virales (RAFAS PRINT)

Pedido por Rafael el 2026-12-01: buscar lo que se está haciendo viral y se pueda usar,
siempre manteniendo nuestro estilo. Los hallazgos viven en `data/viral.json`.

## Qué se toma y qué no
- Se toma: la idea, el tipo de gancho y la forma de armar el video.
- Nunca: el video, el audio, el guion, los dibujos, imágenes o frases de otra persona. Nada se resube.

## Fuentes
- Búsquedas web: reportes de tendencias y noticias de trading, con link y fecha.
- Links, capturas o descripciones que mande Rafael.
- TikTok bloquea la lectura automática de sus páginas desde la nube. No intentarlo ni buscar
  otra forma de entrar. Si Rafael manda solo un link de TikTok, pedirle una captura o que
  cuente qué pasa en el video.

## Filtro: se descarta si
- promete dinero, presume ganancias, da señales de compra o venta o empuja una acción o moneda;
- necesita mostrar una cara, bailar o usar el audio o la música de otro;
- no tiene fecha, tiene más de 30 días o la página parece generada sin datos que la respalden;
- no se puede explicar con líneas blancas sobre negro.

## Nuestro estilo (no cambia)
Líneas blancas sobre fondo negro, voz femenina con reverb, tono con energía, máximo una grosería,
sin música ni colores, 20-35 segundos, guion y dibujos originales, sin promesas, y cierre con
"Follow for more. Not financial advice."

## Cada mañana
1. Hacer 1 a 3 búsquedas de lo que se está haciendo viral esta semana y abrir las fuentes.
2. Agregar de 0 a 3 hallazgos nuevos en `finds`. Si no hay nada bueno, no agregar nada.
   Anotar solo números que la fuente dice, y decir a qué se refieren.
3. Poner en `skipped` lo importante que se descartó y por qué.
4. Marcar `vieja` lo que tenga más de 30 días sin usarse. Dejar máximo 30 en `finds` y 15 en `skipped`.
5. Usar como mucho 2 videos educativos al día con un hallazgo `nueva`. Cuentan dentro de los
   2-3 videos de tendencia de `TRENDS.md`; Donna sigue decidiendo largo y horario.
6. En la línea de `data/log.jsonl` poner `"viral": "<id>"`. Cuando el video quede programado,
   cambiar el hallazgo a `usada` y llenar `used_in` con el título.
7. Con resultados de 48 horas o más, comparar en `LEARNINGS.md` y repetir lo que funcione.

Mariapaz revisa además que no se haya copiado nada y que cada dato venga de una fuente real,
nunca del video viral.

## Formato de `data/viral.json`
- `updated`: hora ISO con zona.
- `finds`: `id`, `date` (cuando se encontró), `name`, `why` (qué se está viendo), `ours` (cómo lo
  hacemos a nuestro estilo), `source` (link https o vacío), `source_name`,
  `status` (`nueva`, `usada` o `vieja`), `used_in`.
- `skipped`: `date`, `name`, `why`.
- `links`: `date`, `url`, `note`. Aquí van los que mande Rafael.
