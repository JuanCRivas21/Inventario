"""Registro local de jornadas. Cantidades en milésimas de unidad, valores en COP."""
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
import os
import sqlite3
from contextlib import contextmanager

BODEGA = "Bodega"
BARRA = "Barra"

def ahora():
    return datetime.now().astimezone().isoformat(sep=" ", timespec="seconds")

def cantidad(texto):
    try:
        n = Decimal(str(texto).replace(",", ".")) * 1000
        if not n.is_finite() or n != n.to_integral_value() or not 0 <= n <= 10**12:
            raise ValueError
        return int(n)
    except (InvalidOperation, ValueError, OverflowError):
        raise ValueError("Use una cantidad positiva o cero, con máximo tres decimales.") from None

def valor(q, precio, contenido):
    if precio is None: return None
    return int((Decimal(q)*precio/contenido).quantize(Decimal(1), rounding=ROUND_HALF_UP))

def pesos(n):
    if n is None: return "Sin costo registrado"
    return "$" + f"{n:,}".replace(",", ".")

def unidades(n):
    return format(Decimal(n)/1000,"f").replace(".",",")

class Datos:
    def __init__(self, ruta=None):
        if ruta is None:
            base = Path(os.environ.get("LOCALAPPDATA", Path.home()))/"ControlDeTurno"
            base.mkdir(parents=True, exist_ok=True)
            ruta = base/"turnos.sqlite3"
        self.db = sqlite3.connect(ruta, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS jornada(id INTEGER PRIMARY KEY, nombre TEXT, inicio TEXT, fin TEXT, compartida INTEGER);
        CREATE UNIQUE INDEX IF NOT EXISTS una_abierta ON jornada((1)) WHERE fin IS NULL;
        CREATE TABLE IF NOT EXISTS caja(j INTEGER REFERENCES jornada, lugar TEXT, persona TEXT, base INTEGER, contado INTEGER, retiros INTEGER, PRIMARY KEY(j,lugar));
        CREATE TABLE IF NOT EXISTS producto(id INTEGER PRIMARY KEY,nombre TEXT UNIQUE COLLATE NOCASE, unidad TEXT, contenido INTEGER,costo INTEGER,precio INTEGER);
        CREATE TABLE IF NOT EXISTS ficha(j INTEGER REFERENCES jornada,p INTEGER REFERENCES producto,costo INTEGER,precio INTEGER, PRIMARY KEY(j,p));
        CREATE TABLE IF NOT EXISTS borrador_barra(j INTEGER,p INTEGER,recibo TEXT,fisico TEXT,PRIMARY KEY(j,p));
        CREATE TABLE IF NOT EXISTS conteo_barra(j INTEGER,p INTEGER, disponible INTEGER,vendido INTEGER,contado INTEGER, PRIMARY KEY(j,p), FOREIGN KEY(j,p) REFERENCES ficha);
        CREATE TABLE IF NOT EXISTS saldo(j INTEGER,p INTEGER,lugar TEXT,inicial INTEGER,actual INTEGER,final INTEGER,PRIMARY KEY(j,p,lugar),FOREIGN KEY(j,p) REFERENCES ficha);
        CREATE TABLE IF NOT EXISTS retiro(id INTEGER PRIMARY KEY,j INTEGER REFERENCES jornada,lugar TEXT,hora TEXT,importe INTEGER,nota TEXT);
        CREATE TABLE IF NOT EXISTS pedido(id INTEGER PRIMARY KEY,j INTEGER REFERENCES jornada,hora TEXT,proveedor TEXT,p INTEGER REFERENCES producto,solicitado INTEGER,recibido INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS movimiento(id INTEGER PRIMARY KEY,j INTEGER REFERENCES jornada,hora TEXT,tipo TEXT,p INTEGER REFERENCES producto,q INTEGER,origen TEXT,destino TEXT,persona TEXT,nota TEXT);
        CREATE TABLE IF NOT EXISTS transferencia(id INTEGER PRIMARY KEY,j INTEGER REFERENCES jornada,hora TEXT,caja TEXT,cuenta TEXT,ref TEXT,importe INTEGER,estado TEXT,verificada TEXT);
        CREATE UNIQUE INDEX IF NOT EXISTS referencia_unica ON transferencia(cuenta COLLATE NOCASE,ref COLLATE NOCASE) WHERE ref<>'';
        """)
    def filas(self, sql, *args):
        return [dict(r) for r in self.db.execute(sql,args)]
    def uno(self,sql,*args):
        rows=self.filas(sql,*args)
        return rows[0] if rows else None
    @contextmanager
    def escritura(self):
        if self.db.in_transaction:
            yield
            return
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
    def abierta(self):
        return self.uno("SELECT * FROM jornada WHERE fin IS NULL")
    def validar(self,j):
        if not self.uno("SELECT id FROM jornada WHERE id=? AND fin IS NULL",j):
            raise ValueError("La jornada ya está cerrada.")
    def cajas(self,j):
        return self.filas("SELECT * FROM caja WHERE j=? ORDER BY lugar",j)
    def lugares(self,j):
        return [BODEGA,BARRA]+[c["lugar"] for c in self.cajas(j)]
    def abrir(self,nombre,cajeros,compartida):
        if not nombre.strip() or not 1<=len(cajeros)<=2 or any(not n.strip() or b<0 for n,b in cajeros):
            raise ValueError("Indique turno, responsable y base de cada caja activa.")
        with self.escritura():
            if self.abierta(): raise ValueError("Hay una jornada abierta.")
            previo=self.uno("SELECT id FROM jornada ORDER BY id DESC LIMIT 1")
            j=self.db.execute("INSERT INTO jornada(nombre,inicio,compartida) VALUES(?,?,?)",(nombre.strip(),ahora(),int(compartida))).lastrowid
            for k,(n,b) in enumerate(cajeros,1):
                self.db.execute("INSERT INTO caja(j,lugar,persona,base) VALUES(?,?,?,?)",(j,f"Caja {k}",n.strip(),b))
            self.db.execute("INSERT INTO ficha SELECT ?,id,costo,precio FROM producto",(j,))
            if previo:
                for r in self.filas("SELECT * FROM saldo WHERE j=? AND actual>0",previo["id"]):
                    if r["lugar"] not in self.lugares(j):
                        raise ValueError("Abra también "+r["lugar"]+" porque allí quedó mercancía.")
                    self.db.execute("INSERT INTO saldo VALUES(?,?,?,?,?,NULL)",(j,r["p"],r["lugar"],r["actual"],r["actual"]))
        return j
    def producto(self,nombre,unidad,contenido,costo,precio):
        if not nombre.strip(): raise ValueError("Escriba el nombre del producto.")
        if not unidad.strip() or contenido<=0: raise ValueError("Revise la unidad y la cantidad por empaque.")
        if precio<=0: raise ValueError("El precio de venta debe superar cero.")
        if costo is not None and costo<0: raise ValueError("Revise el costo opcional.")
        with self.escritura():
            p=self.db.execute("INSERT INTO producto(nombre,unidad,contenido,costo,precio) VALUES(?,?,?,?,?)",(nombre.strip(),unidad.strip(),contenido,costo,precio)).lastrowid
            turno=self.abierta()
            if turno:self.db.execute("INSERT INTO ficha VALUES(?,?,?,?)",(turno["id"],p,costo,precio))
        return p
    def precios(self,p,costo,precio):
        with self.escritura():
            if self.abierta():raise ValueError("Cambie los precios entre jornadas para conservar el cuadre del turno.")
            if precio<=0 or (costo is not None and costo<0):raise ValueError("Ingrese valores mayores que cero.")
            self.db.execute("UPDATE producto SET costo=?,precio=? WHERE id=?",(costo,precio,p))
    def stock(self,j,p,lugar):
        r=self.uno("SELECT actual FROM saldo WHERE j=? AND p=? AND lugar=?",j,p,lugar)
        return r["actual"] if r else 0
    def mover(self,j,p,q,origen,destino,persona,nota=""):
        with self.escritura():
            self.validar(j)
            lugares=self.lugares(j)
            if q<=0 or origen==destino or origen not in lugares+["Proveedor","Apertura"] or destino not in lugares+["Baja"]:
                raise ValueError("Revise origen, destino y cantidad.")
            if origen=="Proveedor" and (destino!=BODEGA or not persona.strip()):
                raise ValueError("Indique proveedor y reciba en bodega.")
            if destino=="Baja" and (origen not in lugares or not nota.strip()):raise ValueError("Indique la causa de la baja.")
            if origen in lugares and self.stock(j,p,origen)<q:raise ValueError("Existencias insuficientes en "+origen)
            for lugar,delta in [(origen,-q),(destino,q)]:
                if lugar in lugares:
                    self.db.execute("INSERT INTO saldo VALUES(?,?,?,0,?,NULL) ON CONFLICT(j,p,lugar) DO UPDATE SET actual=actual+excluded.actual",(j,p,lugar,delta))
            clase="Entrada de proveedor" if origen=="Proveedor" else "Saldo inicial" if origen=="Apertura" else "Baja" if destino=="Baja" else "Traslado"
            self.db.execute("INSERT INTO movimiento(j,hora,tipo,p,q,origen,destino,persona,nota) VALUES(?,?,?,?,?,?,?,?,?)",(j,ahora(),clase,p,q,origen,destino,persona.strip(),nota.strip()))
    def proveedor(self,j,proveedor,lineas,anuncio=False):
        if not proveedor.strip() or not lineas:raise ValueError("Indique el proveedor y agregue al menos un producto.")
        with self.escritura():
            self.validar(j)
            for p,q in lineas:
                if q<=0:raise ValueError("La cantidad debe ser mayor que cero.")
                if anuncio:
                    self.db.execute("INSERT INTO pedido(j,hora,proveedor,p,solicitado) VALUES(?,?,?,?,?)",(j,ahora(),proveedor.strip(),p,q))
                else:self.mover(j,p,q,"Proveedor",BODEGA,proveedor)
    def recibir_pedido(self,j,ident,q):
        with self.escritura():
            r=self.uno("SELECT * FROM pedido WHERE id=?",ident)
            if not r or not 0<q<=r["solicitado"]-r["recibido"]:raise ValueError("Revise la cantidad pendiente.")
            self.mover(j,r["p"],q,"Proveedor",BODEGA,r["proveedor"],f"Pedido #{ident}")
            self.db.execute("UPDATE pedido SET recibido=recibido+? WHERE id=?",(q,ident))
    def transferir(self,j,caja,cuenta,ref,importe,estado):
        with self.escritura():
            self.validar(j)
            if caja not in [x["lugar"] for x in self.cajas(j)] or not cuenta.strip() or importe<=0 or estado not in ("Confirmada","Pendiente"):
                raise ValueError("Revise cuenta, caja, estado y valor.")
            t=ahora()
            self.db.execute("INSERT INTO transferencia(j,hora,caja,cuenta,ref,importe,estado,verificada) VALUES(?,?,?,?,?,?,?,?)",(j,t,caja,cuenta.strip(),ref.strip(),importe,estado,t if estado=="Confirmada" else None))
    def resolver(self,j,ident,estado):
        with self.escritura():
            self.validar(j)
            if estado not in ("Confirmada","Descartada"):raise ValueError("Estado inválido.")
            cur=self.db.execute("UPDATE transferencia SET estado=?,verificada=? WHERE j=? AND id=? AND estado='Pendiente'",(estado,ahora(),j,ident))
            if not cur.rowcount:raise ValueError("Seleccione una transferencia pendiente.")
    def inventario(self,j):
        return self.filas("""SELECT s.*,p.nombre,p.unidad,p.contenido,f.costo,f.precio FROM saldo s JOIN producto p ON p.id=s.p JOIN ficha f ON f.j=s.j AND f.p=s.p WHERE s.j=? ORDER BY s.lugar,p.nombre""",j)
    def movimientos(self,j):
        return self.filas("""SELECT m.*,p.nombre,p.unidad,p.contenido,f.costo FROM movimiento m JOIN producto p ON m.p=p.id JOIN ficha f ON f.j=m.j AND f.p=m.p WHERE m.j=? ORDER BY m.id DESC""",j)
    def pagos(self,j):
        return self.filas("SELECT * FROM transferencia WHERE j=? ORDER BY id DESC",j)
    def retirar(self,j,lugar,importe,nota):
        with self.escritura():
            self.validar(j)
            if lugar not in [c["lugar"] for c in self.cajas(j)] or importe<=0 or not nota.strip():
                raise ValueError("Revise la caja, el valor y el motivo del retiro.")
            self.db.execute("INSERT INTO retiro(j,lugar,hora,importe,nota) VALUES(?,?,?,?,?)",(j,lugar,ahora(),importe,nota.strip()))
    def retiros(self,j):
        return self.filas("SELECT * FROM retiro WHERE j=? ORDER BY id DESC",j)
    def cierre_barra(self,j,conteos):
        with self.escritura():
            self.validar(j)
            stock=[r for r in self.inventario(j) if r["lugar"]==BARRA]
            if not stock or set(conteos)!={r["p"] for r in stock}:
                raise ValueError("Revise los productos del conteo.")
            if self.pagos(j) or self.retiros(j) or any(r["lugar"].startswith("Caja") and r["actual"] for r in self.inventario(j)):
                raise ValueError("Esta jornada también tiene operaciones de caja. Use su cierre de caja.")
            for r in stock:
                vendidos,contado=conteos[r["p"]]
                if min(vendidos,contado)<0:raise ValueError("Revise las cantidades.")
                self.db.execute("INSERT INTO conteo_barra VALUES(?,?,?,?,?)",(j,r["p"],r["actual"],vendidos,contado))
                self.db.execute("UPDATE saldo SET final=?,actual=? WHERE j=? AND p=? AND lugar=?",(contado,contado,j,r["p"],BARRA))
            self.db.execute("UPDATE jornada SET fin=? WHERE id=?",(ahora(),j))
    def cuadre_barra(self,j):
        return self.filas("""SELECT p.nombre,p.unidad,c.disponible,c.vendido,c.disponible-c.vendido AS esperado,c.contado,
        c.contado-c.disponible+c.vendido AS diferencia,p.contenido,f.precio FROM conteo_barra c JOIN producto p ON p.id=c.p
        JOIN ficha f ON f.j=c.j AND f.p=c.p WHERE c.j=? ORDER BY p.nombre""",j)
    def cerrar(self,j,conteos,dinero):
        with self.escritura():
            self.validar(j)
            if any(r["estado"]=="Pendiente" for r in self.pagos(j)):raise ValueError("Verifique o descarte las transferencias pendientes.")
            for r in self.inventario(j):
                n=conteos.get((r["p"],r["lugar"]))
                if n is None or n<0:raise ValueError("Complete todos los conteos físicos.")
                if r["lugar"].startswith("Caja") or r["lugar"]==BARRA:
                    if n>r["actual"]:raise ValueError("El conteo supera las entregas. Revise los movimientos de "+r["nombre"])
                self.db.execute("UPDATE saldo SET final=?,actual=? WHERE j=? AND p=? AND lugar=?",(n,n,j,r["p"],r["lugar"]))
            for c in self.cajas(j):
                v=dinero.get(c["lugar"])
                if v is None or min(v)<0:raise ValueError("Complete el efectivo contado y los retiros.")
                self.db.execute("UPDATE caja SET contado=?,retiros=? WHERE j=? AND lugar=?",(*v,j,c["lugar"]))
            self.db.execute("UPDATE jornada SET fin=? WHERE id=?",(ahora(),j))
    def resumen(self,j):
        turno=self.uno("SELECT * FROM jornada WHERE id=?",j)
        ventas={}
        for r in self.inventario(j):
            loc=r["lugar"]
            if loc==BODEGA:continue
            mov=self.uno("""SELECT COALESCE(SUM(CASE WHEN destino=? THEN q ELSE -q END),0) AS neto FROM movimiento WHERE j=? AND p=? AND (origen=? OR destino=?)""",loc,j,r["p"],loc,loc)
            bruto=valor(r["inicial"]+mov["neto"],r["precio"],r["contenido"])
            resto=valor(r["final"] or 0,r["precio"],r["contenido"])
            a=ventas.setdefault(loc,[0,0])
            a[0]+=bruto
            a[1]+=resto
        filas=[]
        for c in self.cajas(j):
            loc=c["lugar"]
            disponible,restante=ventas.get(loc,[0,0])
            if not turno["compartida"] and loc=="Caja 1":
                b=ventas.get(BARRA,[0,0]);disponible+=b[0];restante+=b[1]
            banco=sum(p["importe"] for p in self.pagos(j) if p["caja"]==loc and p["estado"]=="Confirmada")
            efectivo=None if c["contado"] is None else c["contado"]+c["retiros"]-c["base"]
            esperado=disponible-restante if turno["fin"] and not turno["compartida"] else None
            filas.append(dict(caja=loc,persona=c["persona"],disponible=disponible,restante=restante if turno["fin"] else None,esperado=esperado,efectivo=efectivo,banco=banco,diferencia=None if esperado is None else efectivo+banco-esperado))
        if turno["compartida"]:
            d,r=ventas.get(BARRA,[0,0])
            filas.append(dict(caja=BARRA,persona="Compartida",disponible=d,restante=r if turno["fin"] else None,esperado=None,efectivo=None,banco=0,diferencia=None))
        d=sum(r["disponible"] for r in filas);rest=sum(r["restante"] or 0 for r in filas);ef=sum(r["efectivo"] or 0 for r in filas);bn=sum(r["banco"] for r in filas);fin=bool(turno["fin"])
        filas.append(dict(caja="TOTAL",persona="",disponible=d,restante=rest if fin else None,esperado=d-rest if fin else None,efectivo=ef if fin else None,banco=bn,diferencia=ef+bn-d+rest if fin else None))
        return filas
