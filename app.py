"""Interfaz de escritorio para un operador. Ejecutar con python app.py."""
import sys
import sqlite3
import hashlib
import secrets
import hmac
from pathlib import Path
from decimal import Decimal
from PySide6.QtCore import Qt, QLockFile
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton, QFrame,
    QHBoxLayout, QVBoxLayout, QGridLayout, QFormLayout, QComboBox, QLineEdit,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QScrollArea,
    QDialog, QDialogButtonBox, QMessageBox, QFileDialog, QInputDialog
)
from modelo import Datos, BODEGA, BARRA, cantidad, unidades, valor, pesos
from reporte import exportar
from barra import pantalla

CSS="""
QWidget{font-family:'Segoe UI',sans-serif;font-size:14px;color:#192538;background:#f7f9fc}
QFrame#side,QFrame#card,QDialog,QTableWidget,QLineEdit,QComboBox{background:white}
QFrame#side{border-right:1px solid #dce3ec}
QFrame#card{border:1px solid #dce3ec;border-radius:12px}
QLabel{background:transparent} QLabel#title{font-size:27px;font-weight:700}
QLabel#heading{font-size:18px;font-weight:650} QLabel#metric{font-size:24px;font-weight:700}
QLabel#muted{color:#536579} QPushButton{background:white;border:1px solid #cbd5e1;border-radius:6px;padding:8px 12px;text-align:center}
QPushButton:hover{background:#eaf1fd} QPushButton#primary{background:#195ed7;color:white;border:1px solid #195ed7;font-weight:bold}
QPushButton#nav{text-align:left;border:none;padding:11px} QPushButton#selected{text-align:left;background:#e6effe;color:#134fba;border:none;padding:11px;font-weight:bold}
QLineEdit,QComboBox{border:1px solid #c6d0df;border-radius:5px;padding:6px}
QTableWidget{border:1px solid #dbe2ec;gridline-color:#edf1f6}
QHeaderView::section{background:#eaf0f7;color:#354760;padding:7px;border:none;text-align:left}
"""
CSS += """
QWidget{background:#f6f8fb;color:#172a43}
QFrame#side{background:#edf2f8;border-right:1px solid #d8e1ec}
QFrame#card{background:white;border:1px solid #d6e0ed;border-radius:12px}
QLabel{background:transparent} QLineEdit,QComboBox,QPushButton{background:white}
QLabel#brand{color:#163a69;font-size:20px;font-weight:bold}
QLabel#title{color:#142d50;font-size:30px;font-weight:bold}
QLabel#metric{font-size:29px;color:#183d72}
QPushButton#nav{background:transparent;color:#485d78}
QPushButton#selected{background:#d9e7fd;color:#124999}
QPushButton#primary{background:#215bc1;padding:10px 16px}
QPushButton#primary:hover{background:#174da9}
QLineEdit:focus,QComboBox:focus{border:1px solid #527ac1}
QTableWidget{background:white;alternate-background-color:#f4f8fd;selection-background-color:#dbeaff;selection-color:#172a43}
QTableWidget::item{padding:5px}
QHeaderView::section{background:#e6edf6;color:#314b70;padding:8px;border:none}
QScrollArea{border:none}
"""
def label(t,style=""):
    w=QLabel(str(t));w.setObjectName(style);w.setWordWrap(True);w.setTextFormat(Qt.TextFormat.PlainText);return w

def button(t,fn,style=""):
    b=QPushButton(t);b.setObjectName(style);b.clicked.connect(lambda checked=False:fn());return b

def combo(items):
    w=QComboBox()
    for text,data in items:w.addItem(text,data)
    return w

def opciones(items):
    return combo([(t,t) for t in items])

def entero(s):
    s=s.strip()
    if not s.isdecimal() or len(s)>14:raise ValueError("Ingrese pesos enteros sin puntos, comas ni símbolos.")
    return int(s)

def tabla(headers,rows):
    w=QTableWidget(len(rows),len(headers));w.setHorizontalHeaderLabels(headers)
    for y,row in enumerate(rows):
        for x,v in enumerate(row):w.setItem(y,x,QTableWidgetItem(str(v)))
    w.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);w.verticalHeader().hide();w.setAlternatingRowColors(True);w.setShowGrid(False)
    w.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    w.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    w.horizontalHeader().setStretchLastSection(True);w.setMinimumHeight(140)
    return w

class Form(QDialog):
    def __init__(self,parent,title):
        super().__init__(parent);self.setWindowTitle(title);self.resize(590,440)
        self.layout_=QVBoxLayout(self);self.layout_.addWidget(label(title,"heading"))
        sc=QScrollArea();sc.setWidgetResizable(True);body=QWidget();self.form=QFormLayout(body)
        sc.setWidget(body);self.layout_.addWidget(sc)
    def field(self,t,w):
        self.form.addRow(t,w);return w
    def text(self,t,value=""):
        return self.field(t,QLineEdit(str(value)))
    def submit(self,name,fn):
        box=QDialogButtonBox();box.addButton("Cancelar",QDialogButtonBox.ButtonRole.RejectRole)
        ok=box.addButton(name,QDialogButtonBox.ButtonRole.AcceptRole);ok.setObjectName("primary")
        box.rejected.connect(self.reject)
        def save():
            try:fn()
            except (ValueError,sqlite3.Error,OSError) as exc:
                QMessageBox.warning(self,"Revise los datos",error_text(exc));return
            self.accept()
        ok.clicked.connect(save);self.layout_.addWidget(box);return self.exec()

def error_text(e):
    if isinstance(e,sqlite3.IntegrityError):
        return "Registro duplicado o incompatible. Revise el nombre del producto y la referencia bancaria."
    return str(e)

class Ventana(QMainWindow):
    paginas=["Resumen","Bodega","Barra","Cajas","Transferencias","Movimientos","Reportes"]
    def __init__(self,datos):
        super().__init__();self.d=datos;self.setWindowTitle("Control de turno");self.resize(1220,790)
        self.page="Barra";self.refrescar()
    def ir(self,p):
        self.page=p;self.refrescar()
    def accion(self,t,fn,style=""):
        def run():
            try:fn()
            except (ValueError,sqlite3.Error,OSError) as exc:QMessageBox.warning(self,"Control de turno",error_text(exc))
        return button(t,run,style)
    def refrescar(self):
        self.turno=self.d.abierta();self.j=self.turno["id"] if self.turno else None
        root=QWidget();self.setCentralWidget(root);row=QHBoxLayout(root);row.setContentsMargins(0,0,0,0)
        side=QFrame();side.setObjectName("side");side.setFixedWidth(190);nav=QVBoxLayout(side)
        nav.setContentsMargins(15,26,15,20);nav.addWidget(label("Control de turno","brand"));nav.addSpacing(26)
        for p in self.paginas:nav.addWidget(button(p,lambda p=p:self.ir(p),"selected" if p==self.page else "nav"))
        nav.addStretch();nav.addWidget(label("Operador local","muted"));nav.addWidget(self.accion("Copia de seguridad",self.backup));row.addWidget(side)
        sc=QScrollArea();sc.setWidgetResizable(True);body=QWidget();self.main=QVBoxLayout(body);self.main.setContentsMargins(28,26,28,22);self.main.setSpacing(18);sc.setWidget(body);row.addWidget(sc,1)
        top=QHBoxLayout();top.addWidget(label("Resumen de la jornada" if self.page=="Resumen" else "Inventario de barra" if self.page=="Barra" else self.page,"title"));top.addStretch();top.addWidget(self.accion("Exportar jornada a Excel",self.exportar,"primary"));self.main.addLayout(top)
        if self.j:self.main.addWidget(label(self.turno["inicio"][:10]+"   ·   "+self.turno["nombre"]+"   ·   Turno abierto","muted"))
        else:self.main.addWidget(self.accion("Abrir jornada",self.abrir,"primary"))
        if self.page=="Reportes":self.reportes()
        elif self.page=="Bodega":self.almacen()
        elif not self.j:
            self.main.addWidget(self.bloque("Catálogo de productos",f"{len(self.catalogo())} productos registrados",[("Crear producto",self.nuevo)]))
        elif self.page=="Resumen":self.dashboard()
        elif self.page=="Barra":pantalla(self)
        elif self.page=="Cajas":self.cajas()
        elif self.page=="Transferencias":self.banco()
        elif self.page=="Movimientos":self.historia()
        self.main.addStretch()
    def backup(self):
        path,_=QFileDialog.getSaveFileName(self,"Guardar copia de los datos","Respaldo_turnos.sqlite3","SQLite (*.sqlite3)")
        if path:
            actual=self.d.db.execute("PRAGMA database_list").fetchone()[2]
            if Path(path).resolve()==Path(actual).resolve():raise ValueError("Elija otro archivo para el respaldo.")
            import tempfile,os
            with tempfile.NamedTemporaryFile(dir=Path(path).parent,delete=False) as f:tmp=f.name
            try:
                dst=sqlite3.connect(tmp)
                try:self.d.db.backup(dst)
                finally:dst.close()
                os.replace(tmp,path)
            finally:Path(tmp).unlink(missing_ok=True)
            QMessageBox.information(self,"Copia guardada",path)
    def abrir(self):
        f=Form(self,"Abrir jornada");nom=f.text("Turno","Turno noche")
        n=f.field("Cajas activas",opciones(["1","2"]))
        pers=[];bases=[]
        for k in (1,2):
            pers.append(f.text(f"Caja {k} · responsable"));bases.append(f.text(f"Caja {k} · base COP","0"))
        mod=f.field("Inventario de Barra",opciones(["Se cuadra con Caja 1","Barra compartida · cuadre global"]))
        def guardar():
            a=int(n.currentText());self.d.abrir(nom.text(),[(pers[i].text(),entero(bases[i].text())) for i in range(a)],mod.currentIndex()==1)
        if f.submit("Abrir jornada",guardar):self.refrescar()
    def bloque(self,title,text,actions=()):
        fr=QFrame();fr.setObjectName("card");v=QVBoxLayout(fr);v.setContentsMargins(14,12,14,12)
        v.addWidget(label(title,"heading"));v.addWidget(label(text))
        if actions:
            r=QHBoxLayout()
            for t,fn in actions:r.addWidget(self.accion(t,fn))
            v.addLayout(r)
        return fr
    def dashboard(self):
        rs=self.d.resumen(self.j);total=rs[-1];grid=QGridLayout()
        grid.addWidget(self.bloque("Efectivo","Pendiente de arqueo"),0,0)
        grid.addWidget(self.bloque("Banco confirmado",pesos(total["banco"])),0,1)
        grid.addWidget(self.bloque("Total recaudado","Pendiente de cierre"),0,2);self.main.addLayout(grid)
        inv=self.d.inventario(self.j);g=QGridLayout()
        for col,loc in enumerate([BODEGA,BARRA]):
            importe=None if any(r["actual"] and r["costo"] is None for r in inv if r["lugar"]==loc) else sum(valor(r["actual"],r["costo"],r["contenido"]) or 0 for r in inv if r["lugar"]==loc)
            acts=[("Entrada de proveedor",self.proveedor),("Entregar producto",lambda:self.mov(BODEGA))] if loc==BODEGA else [("Ver inventario",lambda:self.ir(BARRA))]
            g.addWidget(self.bloque(loc,"Valor según movimientos   "+pesos(importe),acts),0,col)
        g.addWidget(self.bloque("Cajas","  ·  ".join(c["lugar"]+" / "+c["persona"] for c in self.d.cajas(self.j)),[("Ver cajas",lambda:self.ir("Cajas"))]),1,0)
        g.addWidget(self.bloque("Transferencias",f'{len(self.d.pagos(self.j))} registros',[("Registrar transferencia",self.pagar)]),1,1)
        self.main.addLayout(g);self.main.addWidget(label("Últimos movimientos","heading"));self.historia(8)
    def acciones(self,items):
        row=QHBoxLayout()
        for t,fn in items:row.addWidget(self.accion(t,fn))
        row.addStretch();self.main.addLayout(row)
    def catalogo(self):
        return self.d.filas("SELECT * FROM producto ORDER BY nombre")
    def nuevo(self,editar=False):
        f=Form(self,"Valores del catálogo" if editar else "Crear producto")
        if editar:
            productos=self.catalogo()
            if not productos:raise ValueError("Cree primero un producto.")
            prod=f.field("Producto",combo([(p["nombre"],p) for p in productos]))
        else:
            nom=f.text("Producto");unidad=f.field("Unidad de conteo",opciones(["botella","unidad","litro","porción"]))
            cont=f.text("Unidades por empaque","1")
        precio=f.text("Venta por empaque (COP)" if editar else "Precio de venta por unidad (COP)")
        costo=f.text("Costo del empaque (opcional)")
        if editar:
            def cargar():
                p=prod.currentData()
                costo.setText("" if p["costo"] is None else str(p["costo"]))
                precio.setText(str(p["precio"]))
            prod.currentIndexChanged.connect(cargar);cargar()
        def monto(campo,nombre):
            import re
            texto=campo.text().strip()
            if re.fullmatch(r"[0-9]{1,3}(?:[.][0-9]{3})+",texto):texto=texto.replace(".","")
            try:return entero(texto)
            except ValueError:raise ValueError("Revise "+nombre+". Ejemplo válido: 140000 o 140.000.") from None
        def guardar():
            a=monto(costo,"el costo") if costo.text().strip() else None
            b=monto(precio,"el precio de venta")
            if editar:self.d.precios(prod.currentData()["id"],a,b)
            else:
                contenido=cantidad(cont.text())
                self.d.producto(nom.text(),unidad.currentText(),contenido,a,valor(contenido,b,1000))
        if f.submit("Guardar",guardar):self.refrescar()
    def almacen(self):
        self.acciones([("Crear producto",self.nuevo),("Cambiar valores",lambda:self.nuevo(True))])
        if self.j:
            self.acciones([("Recibir pedido anunciado",self.pendientes)]);self.lugar(BODEGA)
        else:self.main.addWidget(tabla(["Producto","Unidad","Contenido por caja","Costo por caja","Venta por caja"],[(p["nombre"],p["unidad"],unidades(p["contenido"]),pesos(p["costo"]),pesos(p["precio"])) for p in self.catalogo()]))
    def lugar(self,loc):
        opts=[("Entregar o devolver",lambda:self.mov(loc)),("Registrar baja",lambda:self.mov(loc,"Baja"))]
        if loc==BARRA:
            opts=[("Crear producto",self.nuevo),("Registrar apertura",lambda:self.mov("Apertura",BARRA)),("Cuadrar con recibo",self.cierre_barra)]+opts
        if loc==BODEGA:opts=[("Entrada de proveedor",self.proveedor),("Saldo inicial",lambda:self.mov("Apertura"))]+opts
        self.acciones(opts);self.lista_stock(loc)
    def cierre_barra(self):
        filas=[r for r in self.d.inventario(self.j) if r["lugar"]==BARRA]
        if not filas:raise ValueError("Registre primero las existencias de la barra.")
        f=Form(self,"Cuadre de barra con recibo");f.resize(700,550)
        campos={}
        for r in filas:
            f.form.addRow(label(r["nombre"]+" · disponible "+unidades(r["actual"])+" "+r["unidad"],"heading"))
            campos[r["p"]]=(f.text("Unidades vendidas según recibo"),f.text("Conteo final físico"))
        def guardar():
            conteos={p:(cantidad(a.text()),cantidad(b.text())) for p,(a,b) in campos.items()}
            resumen=[]
            for r in filas:
                ventas,contado=conteos[r["p"]];dif=contado-(r["actual"]-ventas)
                resumen.append(r["nombre"]+" · esperado "+unidades(r["actual"]-ventas)+" · contado "+unidades(contado)+" · diferencia "+unidades(dif))
            if QMessageBox.question(f,"¿Cerrar el turno con este conteo?","\n".join(resumen))!=QMessageBox.StandardButton.Yes:
                raise ValueError("Puede revisar el conteo.")
            self.d.cierre_barra(self.j,conteos)
        if f.submit("Revisar cierre",guardar):self.ir("Reportes")
    def lista_stock(self,loc):
        self.main.addWidget(tabla(["Producto","Cajas equivalentes","Cantidad","Unidad","Valor al costo"],[(r["nombre"],f'{r["actual"]/r["contenido"]:.3f}',unidades(r["actual"]),r["unidad"],pesos(valor(r["actual"],r["costo"],r["contenido"]))) for r in self.d.inventario(self.j) if r["lugar"]==loc]))
    def proveedor(self):
        productos=self.catalogo()
        if not productos:
            self.nuevo();productos=self.catalogo()
            if not productos:return
        f=Form(self,"Entrada de proveedor");prov=f.text("Nombre del proveedor")
        estado=f.field("Operación",opciones(["Recibir ahora","Anotar pedido anunciado"]))
        prod=f.field("Producto",combo([(p["nombre"],p) for p in productos]))
        def agregar_catalogo():
            self.nuevo()
            prod.clear()
            for p in self.catalogo():prod.addItem(p["nombre"],p)
        f.form.addRow(self.accion("Crear producto",agregar_catalogo))
        qty=f.text("Cantidad");modo=f.field("Presentación",opciones(["Cajas completas","Unidades o litros"]))
        items=[];lista=label("");f.form.addRow(lista)
        def agregar():
            p=prod.currentData();q=cantidad(qty.text())
            if modo.currentIndex()==0:
                if q%1000:raise ValueError("Use cajas enteras o cambie a unidades.")
                q=q//1000*p["contenido"]
            if q<=0:raise ValueError("Indique una cantidad mayor que cero.")
            items.append((p,q));qty.clear();actualizar()
        def actualizar():lista.setText("\n".join(p["nombre"]+" · "+unidades(q)+" "+p["unidad"] for p,q in items))
        def quitar():
            if items:items.pop();actualizar()
        f.form.addRow(self.accion("Agregar a la lista",agregar),self.accion("Quitar última línea",quitar))
        def guardar():
            if qty.text().strip():agregar()
            self.d.proveedor(self.j,prov.text(),[(p["id"],q) for p,q in items],estado.currentIndex()==1)
        if f.submit("Guardar entrada o pedido",guardar):self.refrescar()
    def pendientes(self):
        rows=self.d.filas("SELECT a.*,p.nombre,p.unidad FROM pedido a JOIN producto p ON p.id=a.p WHERE a.recibido<a.solicitado ORDER BY a.id")
        if not rows:raise ValueError("No hay pedidos pendientes.")
        f=Form(self,"Recibir un pedido anunciado")
        sel=f.field("Pendiente",combo([(r["proveedor"]+" · "+r["nombre"]+" · "+unidades(r["solicitado"]-r["recibido"])+" "+r["unidad"],r["id"]) for r in rows]))
        q=f.text("Cantidad recibida (unidades o litros)")
        if f.submit("Ingresar a bodega",lambda:self.d.recibir_pedido(self.j,sel.currentData(),cantidad(q.text()))):self.refrescar()
    def mov(self,orig,dest=None):
        productos=self.catalogo()
        if not productos:
            self.nuevo();productos=self.catalogo()
            if not productos:return
        f=Form(self,"Entrada de proveedor" if orig=="Proveedor" else "Movimiento de inventario")
        prod=f.field("Producto",combo([(p["nombre"],p) for p in productos]))
        f.field("Origen",label(orig))
        disponibles=self.d.lugares(self.j)
        destinos=[dest] if dest else [BODEGA] if orig=="Proveedor" else [l for l in disponibles if l!=orig]
        dst=f.field("Destino",opciones(destinos));modo=f.field("Registrar en",opciones(["Cajas de producto","Unidades o litros"]))
        q=f.text("Cantidad");persona=f.text("Proveedor / persona que recibe");nota=f.text("Nota o motivo de baja")
        prev=label("");f.form.addRow(prev)
        def cant():
            p=prod.currentData();v=cantidad(q.text())
            if modo.currentIndex()==0:
                if v%1000:raise ValueError("Para cajas abiertas use unidades o litros.")
                v=v//1000*p["contenido"]
            return v
        def mostrar():
            p=prod.currentData();local=dst.currentText()
            try:n=cant()
            except ValueError:n=0
            lines=[f'Contenido por caja: {unidades(p["contenido"])} {p["unidad"]}. Valor del movimiento: {pesos(valor(n,p["costo"],p["contenido"]))}']
            for l,delta in [(orig,-n),(local,n)]:
                if l in disponibles:
                    antes=self.d.stock(self.j,p["id"],l);lines.append(f"{l}: {unidades(antes)} → {unidades(antes+delta)} {p['unidad']}")
            prev.setText("\n".join(lines))
        def responsable():
            registros={c["lugar"]:c["persona"] for c in self.d.cajas(self.j)}
            persona.setText(registros.get(dst.currentText(),registros.get(orig,"")));mostrar()
        dst.currentIndexChanged.connect(responsable);prod.currentIndexChanged.connect(mostrar);modo.currentIndexChanged.connect(mostrar);q.textChanged.connect(mostrar);responsable()
        def guardar():
            self.d.mover(self.j,prod.currentData()["id"],cant(),orig,dst.currentText(),persona.text(),nota.text())
        if f.submit("Confirmar movimiento",guardar):self.refrescar()
    def retirar(self,loc):
        f=Form(self,"Retiro de efectivo · "+loc);v=f.text("Valor COP");motivo=f.text("Motivo")
        if f.submit("Guardar retiro",lambda:self.d.retirar(self.j,loc,entero(v.text()),motivo.text())):self.refrescar()
    def cajas(self):
        for c in self.d.cajas(self.j):
            loc=c["lugar"];self.main.addWidget(label(loc+" · "+c["persona"]+"  |  Base "+pesos(c["base"]),"heading"))
            self.acciones([("Registrar retiro",lambda loc=loc:self.retirar(loc)),("Devolver o trasladar",lambda loc=loc:self.mov(loc)),("Registrar baja",lambda loc=loc:self.mov(loc,"Baja"))]);self.lista_stock(loc)
        self.main.addWidget(self.accion("Contar y cerrar jornada",self.cerrar,"primary"))
    def historia(self,lim=None):
        mov=[(m["hora"],m["tipo"],m["nombre"],m["origen"]+" → "+m["destino"],unidades(m["q"])+" "+m["unidad"],m["persona"]) for m in self.d.movimientos(self.j)]
        mov.extend((r["hora"],"Retiro",r["nota"],r["lugar"],pesos(r["importe"]),"") for r in self.d.retiros(self.j))
        mov.extend((p["hora"],"Transferencia",p["estado"],p["caja"]+" → "+p["cuenta"],pesos(p["importe"]),p["ref"]) for p in self.d.pagos(self.j))
        self.main.addWidget(tabla(["Fecha y hora","Movimiento","Detalle","Recorrido","Cantidad o valor","Responsable / referencia"],sorted(mov,reverse=True)[:lim]))
    def pagar(self):
        f=Form(self,"Registrar transferencia")
        caja=f.field("Caja",combo([(c["lugar"]+" · "+c["persona"],c["lugar"]) for c in self.d.cajas(self.j)]))
        cuenta=f.text("Cuenta receptora (alias)","Principal");ref=f.text("Referencia bancaria");v=f.text("Valor COP")
        estado=f.field("Estado",opciones(["Confirmada","Pendiente"]))
        def guardar():self.d.transferir(self.j,caja.currentData(),cuenta.text(),ref.text(),entero(v.text()),estado.currentText())
        if f.submit("Guardar transferencia",guardar):self.refrescar()
    def banco(self):
        ps=self.d.pagos(self.j);self.acciones([("Registrar transferencia",self.pagar)])
        self.main.addWidget(tabla(["Registro","Caja","Cuenta","Referencia","Valor","Estado"],[(p["hora"],p["caja"],p["cuenta"],p["ref"],pesos(p["importe"]),p["estado"]) for p in ps]))
        pendientes=[p for p in ps if p["estado"]=="Pendiente"]
        if pendientes:
            selector=combo([(f'{p["hora"]} · {p["caja"]} · {pesos(p["importe"])} · {p["ref"]}',p["id"]) for p in pendientes]);self.main.addWidget(selector)
            def resolver(s):
                self.d.resolver(self.j,selector.currentData(),s);self.refrescar()
            self.acciones([("Confirmar abono",lambda:resolver("Confirmada")),("Descartar pendiente",lambda:resolver("Descartada"))])
    def cerrar(self):
        f=Form(self,"Conteo físico y arqueo");f.resize(750,580);inv=self.d.inventario(self.j)
        campos={};arqueos={}
        f.form.addRow(label("Escriba el conteo físico en la unidad indicada. Ingrese cero si no quedó producto."))
        for r in inv:
            campos[r["p"],r["lugar"]]=f.text(r["lugar"]+" · "+r["nombre"]+" ("+r["unidad"]+")")
        for c in self.d.cajas(self.j):
            loc=c["lugar"];arqueos[loc]=(f.text(loc+" · efectivo físico con base (COP)"),f.text(loc+" · total retirado en el turno (COP)",sum(r["importe"] for r in self.d.retiros(self.j) if r["lugar"]==loc)))
        def guardar():
            counts={k:cantidad(w.text()) for k,w in campos.items()}
            money={k:(entero(a.text()),entero(b.text())) for k,(a,b) in arqueos.items()}
            if QMessageBox.question(f,"Confirmar cierre","¿Guardar estos conteos y finalizar la jornada? Los valores quedarán registrados para el Excel.")!=QMessageBox.StandardButton.Yes:raise ValueError("Puede revisar los conteos.")
            self.d.cerrar(self.j,counts,money)
        if f.submit("Revisar y finalizar",guardar):self.ir("Reportes")
    def jornadas(self):
        return self.d.filas("SELECT * FROM jornada ORDER BY id DESC")
    def reportes(self):
        rows=self.jornadas()
        if not rows:self.main.addWidget(label("Todavía no hay jornadas."));return
        selector=combo([(f'#{r["id"]} · {r["inicio"]} · {r["nombre"]}',r["id"]) for r in rows]);self.main.addWidget(selector)
        self.main.addWidget(self.accion("Exportar jornada seleccionada",lambda:self.archivo(selector.currentData())))
        holder=QVBoxLayout();self.main.addLayout(holder)
        def ver():
            if holder.count():holder.takeAt(0).widget().deleteLater()
            barra=self.d.cuadre_barra(selector.currentData())
            if barra:
                holder.addWidget(tabla(["Producto","Disponible","Vendido (recibo)","Esperado","Contado","Diferencia"],[[r["nombre"]]+[unidades(r[k]) for k in ["disponible","vendido","esperado","contado","diferencia"]] for r in barra]))
                return
            rs=self.d.resumen(selector.currentData())
            def fmt(n):return pesos(n) if n is not None else "—"
            holder.addWidget(tabla(["Caja","Responsable","Esperado","Efectivo","Banco","Diferencia"],[(r["caja"],r["persona"],fmt(r["esperado"]),fmt(r["efectivo"]),fmt(r["banco"]),fmt(r["diferencia"])) for r in rs]))
        selector.currentIndexChanged.connect(ver);ver()
    def exportar(self):
        if self.j:self.archivo(self.j)
        elif self.jornadas():self.ir("Reportes")
        else:raise ValueError("Abra una jornada para generar su primer informe.")
    def archivo(self,j):
        dia=self.d.uno("SELECT inicio FROM jornada WHERE id=?",j)["inicio"][:10]
        path,_=QFileDialog.getSaveFileName(self,"Guardar informe",f"Jornada_{dia}_{j}.xlsx","Libro de Excel (*.xlsx)")
        if path:
            try:exportar(self.d,j,path)
            except PermissionError:raise ValueError("Cierre el archivo en Excel o elija otro nombre.") from None
            QMessageBox.information(self,"Excel guardado",path)

def acceso(d):
    d.db.execute("CREATE TABLE IF NOT EXISTS acceso(id INTEGER PRIMARY KEY CHECK(id=1),sal BLOB,clave BLOB)")
    registro=d.uno("SELECT * FROM acceso WHERE id=1")
    while True:
        clave,ok=QInputDialog.getText(None,"Acceso local","Ingrese su contraseña" if registro else "Cree una contraseña local (mínimo 8 caracteres)",QLineEdit.EchoMode.Password)
        if not ok:return False
        sal=registro["sal"] if registro else secrets.token_bytes(16)
        digest=hashlib.pbkdf2_hmac("sha256",clave.encode(),sal,600000)
        if registro and hmac.compare_digest(registro["clave"],digest):return True
        if not registro and len(clave)>=8:
            rep,ok=QInputDialog.getText(None,"Confirmación","Repita la contraseña",QLineEdit.EchoMode.Password)
            if not ok:return False
            if rep==clave:
                d.db.execute("INSERT INTO acceso VALUES(1,?,?)",(sal,digest));return True
        QMessageBox.warning(None,"Acceso","Revise la contraseña e intente de nuevo.")

if __name__=="__main__":
    app=QApplication(sys.argv);app.setStyle("Fusion");app.setStyleSheet(CSS)
    datos=Datos()
    lock=QLockFile(datos.db.execute("PRAGMA database_list").fetchone()[2]+".lock")
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None,"Control de turno","La aplicación ya está abierta.");sys.exit(0)
    if acceso(datos):
        ventana=Ventana(datos);ventana.show();sys.exit(app.exec())
