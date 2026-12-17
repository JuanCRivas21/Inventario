# Control de turno

Aplicación de escritorio para un único operador. Registra el inventario y los pagos en un computador y genera un Excel por jornada. Los nombres de los cajeros identifican a los responsables de las entregas. El programa funciona sin el sistema de ventas del local.

## 1. Preparar Windows y VS Code

1. Instale Python 3.12 de 64 bits para Windows desde https://www.python.org/downloads/windows/ si aún no lo tiene. En el instalador clásico marque **Add python.exe to PATH** y mantenga el lanzador **py**. Cierre y vuelva a abrir VS Code después de instalar Python.
2. Extraiga todo el ZIP en una carpeta personal, por ejemplo Documentos. En VS Code elija **Archivo → Abrir carpeta** y seleccione la carpeta que contiene **app.py**, **requirements.txt** y este archivo. Extraiga antes de abrir.
3. En Extensiones puede instalar **Python**, publicada por Microsoft, para seleccionar el intérprete y usar el botón de ejecución. Los comandos de terminal también funcionan directamente.
4. En la barra superior abra **Terminal → Nueva terminal**. La consola se abre en la parte inferior. Ejecute cada línea por separado.

~~~powershell
py -3.12 --version
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe prueba.py
.\.venv\Scripts\python.exe app.py
~~~

La instalación de los dos paquetes requiere conexión una vez. Para trabajar, guardar y exportar después, puede desconectar internet. Si Windows reconoce únicamente el comando python, compruebe **python --version**. Si muestra Python 3.12 de 64 bits, puede usar **python -m venv .venv**. Los comandos que comienzan por .venv son iguales. Si no encuentra requirements.txt, abra la carpeta interior del proyecto.

La prueba debería imprimir **OK**. Usa datos temporales. La primera ejecución de la aplicación pide crear y confirmar su contraseña local. Guárdela. En las siguientes ejecuciones deberá introducirla.

## 2. Volver a abrirla

Haga doble clic en **Iniciar.cmd** o ejecute el último comando desde la terminal. Para un acceso directo en Windows, haga clic derecho sobre Iniciar.cmd y elija **Enviar a → Escritorio (crear acceso directo)** dentro del menú clásico. Con la extensión de Python también puede pulsar Ctrl+Shift+P, buscar **Python: Select Interpreter**, seleccionar el Python de .venv y abrir app.py. Si mueve el proyecto a otra carpeta, vuelva a crear el entorno virtual allí siguiendo los comandos anteriores.

## 3. Primera jornada

1. En **Bodega → Crear producto** escriba el nombre, la unidad base, cuántas unidades contiene una caja, el costo por caja y su valor de venta equivalente. Para Bucana puede usar litro y 6 si la presentación realmente contiene 6 litros. Si el local vende por botella use botella como unidad. Para conteos fraccionarios se admiten hasta tres decimales. Los importes se ingresan en pesos enteros sin separadores. Los valores se definen con los datos del local.
2. En **Abrir jornada** indique el nombre del turno, una o dos cajas, el responsable de cada una y la base para dar cambio. Seleccione cómo se concilia el stock de Barra. En el modo de cajas separadas, la Barra se suma a Caja 1. Si varios cajeros cobran de la misma barra, use **Barra compartida** y revise la diferencia en el total. La jornada sigue abierta si pasa la medianoche.
3. Use **Bodega → Saldo inicial** para registrar mercancía que ya tenía cuando comienza a usar la aplicación. Puede seleccionar su ubicación real. En jornadas posteriores se arrastra el saldo físico del cierre anterior. Registre saldo inicial solo para incorporar existencias aún sin registrar.
4. En **Entrada de proveedor** indique el proveedor, seleccione producto y cantidad, y pulse **Agregar a la lista**. Repita para otros productos. **Recibir ahora** suma el pedido a bodega al guardar. **Anotar pedido anunciado** registra la expectativa. Al llegar la mercancía, use **Bodega → Recibir pedido anunciado** e indique la cantidad recibida en unidades o litros. Una recepción parcial conserva el resto pendiente.
5. En **Entregar producto** seleccione producto, cantidad y destino. Revise la vista previa, el cajero asignado y el valor. Al confirmar se actualizan ambos saldos en una operación. Use **Cajas → Devolver o trasladar** cuando el producto vuelva a bodega y **Registrar baja** para una rotura o cortesía. Registre cada causa en su momento.
6. Verifique en el teléfono el abono recibido por QR. En **Transferencias → Registrar transferencia** seleccione caja, cuenta, valor y estado. Una referencia ya utilizada en esa cuenta se rechaza. Si aún espera verificar el ingreso, deje su estado pendiente. Cuando lo compruebe use la opción de confirmar. Los pendientes descartados conservan su registro.
7. Si retira efectivo durante la noche, use **Cajas → Registrar retiro** con el motivo. Los retiros registrados aparecen sumados en el arqueo.
8. En **Cajas → Contar y cerrar jornada** ingrese lo que quedó físicamente en cada ubicación (unidad del catálogo, no cajas de empaque), el efectivo que hay en cada cajón, incluida la base, y el total retirado. Antes de cerrar, resuelva las transferencias pendientes. Un cierre definitivo conserva los datos para su consulta.
9. En **Reportes**, seleccione la jornada y pulse **Exportar jornada seleccionada**. También puede usar el botón superior durante la noche para un reporte en curso. Abra el .xlsx y envíelo usted mismo desde el medio habitual. Puede volver a generar el archivo de un turno anterior.

## 4. Leer el informe

La primera hoja muestra por caja los productos disponibles para cobro (saldo inicial más entradas netas de devoluciones y bajas), el producto restante, el esperado, efectivo, banco, recaudo y diferencia. El esperado y el restante se valoran al precio de venta del turno. La bodega se valora al costo configurado del turno.

- **Efectivo neto** = efectivo contado + total retirado − base de apertura.
- **Recaudo esperado** = valor disponible para cobro − valor restante según conteo.
- **Diferencia** = efectivo neto + transferencias confirmadas − esperado. Un negativo indica faltante respecto al esperado.
- Los campos que requieren conteo se muestran pendientes durante la noche. La aplicación no importa ventas del POS. En modo compartido el cuadre contra producto se calcula para toda la jornada.
- Bodega, Barra, Inventario cajas, Movimientos, Transferencias, Retiros, Pedidos y Arqueo detallan las cifras. Compare el saldo según movimientos contra el conteo final de bodega para identificar diferencias físicas. El valor por caja del catálogo se usa para todo el turno. Para cambiarlo elija **Bodega → Cambiar valores** entre jornadas. Se trata de un control operativo a costo configurado, sin costeo por lotes.
- El ejemplo supone un único valor de venta por presentación y jornada. Promociones con precios distintos requieren definir su tratamiento antes de usar este cálculo en una noche real.

## 5. Datos y respaldo

En Windows la base de datos se guarda en **%LOCALAPPDATA%\ControlDeTurno\turnos.sqlite3**, fuera de la carpeta del código. Puede pegar **%LOCALAPPDATA%\ControlDeTurno** en la barra de direcciones del Explorador. El programa toma la fecha y hora del computador. Mantenga el reloj en la hora local correcta.

Use **Copia de seguridad** y guarde periódicamente una copia en otra unidad. El Excel es un reporte. Para recuperar toda la aplicación en otro equipo, instale el proyecto y, con la aplicación cerrada, copie el respaldo a la carpeta indicada con el nombre **turnos.sqlite3**. Si ya existe una base en el destino, conserve una copia antes de reemplazarla. El respaldo incluye su acceso del programa. Use su cuenta personal de Windows para proteger los archivos. La contraseña controla el ingreso a la aplicación; la base y los Excel no están cifrados.

## Archivos que puede editar

| Archivo | Contenido |
|---|---|
| app.py | Pantallas, menú, formularios, acceso local y botones |
| modelo.py | Inventario, jornadas, traslados, pagos, arqueo y persistencia SQLite |
| reporte.py | Diseño y contenido del Excel diario |
| prueba.py | Ensayo automático de una jornada y cierre histórico |
| requirements.txt | Dependencias de Python |
| Iniciar.cmd | Inicio de la aplicación en Windows después de la instalación |

Las cámaras quedan para una etapa posterior. El registro bancario es manual tras verificar el movimiento en el teléfono.
