"""Exportación atómica. El reporte lee las fichas históricas del turno elegido."""
from pathlib import Path
from tempfile import NamedTemporaryFile
import os
import xlsxwriter
from modelo import valor

def exportar(datos,j,ruta):
    ruta=Path(ruta)
    turno=datos.uno("SELECT * FROM jornada WHERE id=?",j)
    estado="Cierre definitivo" if turno["fin"] else "Jornada en curso"
    temporal=NamedTemporaryFile(dir=ruta.parent,suffix=".xlsx",delete=False)
    temporal.close()
    try:
        with xlsxwriter.Workbook(temporal.name,{"strings_to_formulas":False,"strings_to_urls":False}) as w:
            titulo=w.add_format({"bold":True,"font_size":20,"bg_color":"#142842","font_color":"white","valign":"vcenter"})
            sub=w.add_format({"font_color":"#31465B","bg_color":"#EDF3FA","valign":"vcenter"})
            header=w.add_format({"bold":True,"font_color":"white","bg_color":"#225588","text_wrap":True,"valign":"vcenter"})
            def estilo(total,moneda):
                return w.add_format({"bold":total,"bg_color":"#DEF0EB" if total else "#FFFFFF","bottom":1,"bottom_color":"#DCE4EE","num_format":'"$"#,##0;[Red]("$"#,##0);"$"0' if moneda else "General"})
            estilos={(t,m):estilo(t,m) for t in [True,False] for m in [True,False]}
            def hoja(nombre,titulo_hoja,nota,cols,rows,monedas=()):
                s=w.add_worksheet(nombre);s.hide_gridlines(2)
                s.merge_range(0,0,0,len(cols)-1,titulo_hoja,titulo);s.set_row(0,38)
                s.merge_range(1,0,1,len(cols)-1,nota,sub);s.set_row(1,28)
                s.write_row(3,0,cols,header);s.set_row(3,32)
                for idx,col in enumerate(cols):
                    s.set_column(idx,idx,max(17,min(38,len(col)+4),30 if col in ("Fecha y hora","Verificada","Producto","Nota") else 0))
                for n,row in enumerate(rows,4):
                    for k,v in enumerate(row):
                        s.write(n,k,v,estilos[(row[0]=="TOTAL",k in monedas)])
                s.freeze_panes(4,1);s.autofilter(3,0,max(3,len(rows)+3),len(cols)-1)
                s.set_landscape();s.fit_to_pages(1,0);s.repeat_rows(0,3);s.set_paper(9)
                s.set_footer("&LControl de turno&R&P / &N")
            barra=datos.cuadre_barra(j)
            if barra:
                hoja("Resumen","Cierre de barra · "+turno["nombre"],turno["inicio"]+"  —  "+turno["fin"],["Producto","Unidad","Disponible antes de ventas","Vendido según recibo","Esperado","Conteo final","Diferencia","Resultado","Ventas según recibo"],[[r["nombre"],r["unidad"],r["disponible"]/1000,r["vendido"]/1000,r["esperado"]/1000,r["contado"]/1000,r["diferencia"]/1000,"Cuadra" if not r["diferencia"] else "Falta" if r["diferencia"]<0 else "Sobra",valor(r["vendido"],r["precio"],r["contenido"])] for r in barra],[8])
                sheet=w.get_worksheet_by_name("Resumen")
                sheet.set_tab_color("#215BC1")
                sheet.set_column(0,0,29);sheet.set_column(7,7,16)
                for result,color,bg in [("Falta","#9C4420","#FFE8DA"),("Sobra","#254D99","#E4ECFF"),("Cuadra","#19705B","#DEF2EA")]:
                    sheet.conditional_format(4,7,3+len(barra),7,{"type":"cell","criteria":"equal to","value":'"'+result+'"',"format":w.add_format({"font_color":color,"bg_color":bg,"bold":True})})
                total=sum(valor(r["vendido"],r["precio"],r["contenido"]) for r in barra)
                n=5+len(barra)
                sheet.merge_range(n,0,n,7,"TOTAL VENTAS SEGÚN RECIBO",estilos[True,False]);sheet.write_number(n,8,total,estilos[True,True])
                sheet.set_row(n,26)
            else:
                resumen=datos.resumen(j)
                def linea(r):
                    return [r["caja"],r["persona"],r["disponible"],r["restante"],r["esperado"],r["efectivo"],r["banco"],None if r["efectivo"] is None else r["efectivo"]+r["banco"],r["diferencia"]]
                hoja("Resumen","Informe de jornada  ·  "+estado,turno["nombre"]+"   |   Apertura "+turno["inicio"]+"   |   Cierre "+(turno["fin"] or "Pendiente"),["Caja","Responsable","Producto disponible¹","Producto restante","Recaudo esperado","Efectivo neto","Banco confirmado","Total recaudado","Diferencia"],[linea(r) for r in resumen],range(2,9))
                s=w.get_worksheet_by_name("Resumen");n=len(resumen)+5
                s.merge_range(n,0,n,8,"¹ Disponible para cobro al valor de venta: saldo inicial + entregas netas de devoluciones y bajas.",sub)
                s.merge_range(n+1,0,n+1,8,"Diferencia = efectivo neto + banco confirmado − esperado. Con barra compartida se calcula en el total.",sub)
            inv=datos.inventario(j);mov=datos.movimientos(j)
            for nombre,grupo in [("Bodega",lambda l:l=="Bodega"),("Barra",lambda l:l=="Barra"),("Inventario cajas",lambda l:l.startswith("Caja"))]:
                rows=[]
                for r in inv:
                    if not grupo(r["lugar"]):continue
                    net=sum((m["q"] if m["destino"]==r["lugar"] else -m["q"]) for m in mov if m["p"]==r["p"] and r["lugar"] in [m["origen"],m["destino"]])
                    teorico=r["inicial"]+net
                    rows.append([r["lugar"],r["nombre"],r["unidad"],r["contenido"]/1000,r["inicial"]/1000,teorico/1000,None if r["final"] is None else r["final"]/1000,r["actual"]/r["contenido"],r["costo"],r["precio"],valor(r["actual"],r["costo"],r["contenido"])])
                hoja(nombre,"Existencias · "+nombre,"Cantidades en la unidad del producto. Cajas equivalentes admite fracciones.",["Lugar","Producto","Unidad","Contenido por caja","Apertura","Saldo por movimientos","Conteo final","Cajas equivalentes","Costo por caja","Venta por caja","Valor al costo"],rows,[8,9,10])
            hoja("Movimientos","Historial de inventario",estado,["Fecha y hora","Movimiento","Producto","Origen","Destino","Cantidad","Unidad","Cajas equivalentes","Valor al costo","Proveedor o responsable","Nota"],[[m["hora"],m["tipo"],m["nombre"],m["origen"],m["destino"],m["q"]/1000,m["unidad"],m["q"]/m["contenido"],valor(m["q"],m["costo"],m["contenido"]),m["persona"],m["nota"]] for m in mov],[8])
            hoja("Transferencias","Transferencias bancarias",estado,["Fecha y hora","Caja","Cuenta","Referencia","Estado","Importe","Verificada"],[[p["hora"],p["caja"],p["cuenta"],p["ref"],p["estado"],p["importe"],p["verificada"]] for p in datos.pagos(j)],[5])
            hoja("Retiros","Retiros de efectivo",estado,["Fecha y hora","Caja","Motivo","Importe"],[[r["hora"],r["lugar"],r["nota"],r["importe"]] for r in datos.retiros(j)],[3])
            pedidos=datos.filas("SELECT a.*,p.nombre,p.unidad FROM pedido a JOIN producto p ON p.id=a.p WHERE a.j=? ORDER BY a.id",j)
            hoja("Pedidos","Avisos de proveedor", "El inventario ingresa con la recepción física. Consulte Movimientos para las entregas.",["Pedido","Fecha y hora","Proveedor","Producto","Anunciado","Unidad"],[[r["id"],r["hora"],r["proveedor"],r["nombre"],r["solicitado"]/1000,r["unidad"]] for r in pedidos])
            hoja("Arqueo","Arqueo de efectivo",estado,["Caja","Responsable","Base inicial","Efectivo contado","Retiros","Efectivo neto"],[[c["lugar"],c["persona"],c["base"],c["contado"],c["retiros"],None if c["contado"] is None else c["contado"]+c["retiros"]-c["base"]] for c in datos.cajas(j)],[2,3,4,5])
        os.replace(temporal.name,ruta)
    finally:
        Path(temporal.name).unlink(missing_ok=True)
