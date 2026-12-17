"""Prueba independiente: usa una carpeta temporal y no altera registros personales."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import sqlite3
from modelo import Datos,cantidad
from reporte import exportar
def probar():
    with TemporaryDirectory() as folder:
        root=Path(folder);db=root/"ensayo.db";d=Datos(db)
        p=d.producto("Bucana","litro",cantidad(6),2_000_000,2_400_000)
        j=d.abrir("Turno noche",[("Camila Picasso",100_000)],False)
        d.proveedor(j,"Distribuidor de prueba",[(p,cantidad(120))],True)
        assert d.stock(j,p,"Bodega")==0
        d.recibir_pedido(j,1,cantidad(120))
        d.mover(j,p,cantidad(60),"Bodega","Caja 1","Camila Picasso")
        assert d.stock(j,p,"Bodega")==cantidad(60)
        try:d.mover(j,p,cantidad(61),"Bodega","Caja 1","Camila")
        except ValueError:pass
        else:raise AssertionError("Se permitió entregar más de lo disponible")
        d.transferir(j,"Caja 1","Principal","AB-01",200_000,"Pendiente")
        try:d.transferir(j,"Caja 1","Principal","ab-01",200_000,"Confirmada")
        except sqlite3.IntegrityError:pass
        else:raise AssertionError("Referencia repetida")
        assert d.resumen(j)[-1]["banco"]==0
        d.resolver(j,1,"Confirmada");d.db.close();d=Datos(db)
        assert d.abierta()["id"]==j
        # Quedaron nueve cajas; una vendida por 2.400.000. Caja incluye base de 100.000.
        d.cerrar(j,{(p,"Bodega"):cantidad(60),(p,"Caja 1"):cantidad(54)},{"Caja 1":(2_300_000,0)})
        r=d.resumen(j)[-1]
        assert (r["esperado"],r["efectivo"],r["banco"],r["diferencia"])==(2400000,2200000,200000,0)
        d.precios(p,2100000,3000000)
        j2=d.abrir("Turno siguiente",[("Ana",0),("Luis",0)],True)
        assert d.stock(j2,p,"Caja 1")==cantidad(54)
        d.mover(j2,p,cantidad(6),"Bodega","Barra","Ana")
        d.cerrar(j2,{(p,"Bodega"):cantidad(54),(p,"Barra"):0,(p,"Caja 1"):cantidad(54)},{"Caja 1":(1000000,0),"Caja 2":(2000000,0)})
        assert d.resumen(j2)[-1]["diferencia"]==0
        assert d.resumen(j2)[0]["diferencia"] is None
        assert d.resumen(j)[-1]==r
        fichero=root/"reporte.xlsx";exportar(d,j,fichero)
        with ZipFile(fichero) as z:
            assert z.testzip() is None and "2400000" in z.read("xl/worksheets/sheet1.xml").decode()
        d.db.close()
    print("OK: recepción, traslado, referencia única, reapertura, cierre, barra compartida, precios históricos y Excel.")
if __name__=="__main__":probar()
