"""Mesa de conteo. Los valores del recibo y del estante se guardan al escribir."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QGridLayout, QFrame, QLabel, QLineEdit, QComboBox, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox
from modelo import BARRA, cantidad, unidades, valor, pesos

def pantalla(v):
    from app import label
    db, j = v.d, v.j
    rows = [r for r in db.inventario(j) if r["lugar"] == BARRA]
    apertura = {r["p"]:r["inicial"] for r in rows}
    for mov in db.movimientos(j):
        if mov["origen"] == "Apertura" and mov["destino"] == BARRA:
            apertura[mov["p"]] += mov["q"]
    drafts = {r["p"]:r for r in db.filas("SELECT * FROM borrador_barra WHERE j=?",j)}
    metrics = QGridLayout()
    values = []
    for col,title in enumerate(["Productos en barra","Ventas según recibo","Productos con diferencia"]):
        frame = QFrame(); frame.setObjectName("card")
        lay = QVBoxLayout(frame); lay.setContentsMargins(18,13,18,14)
        lay.addWidget(label(title,"muted")); number=label("—","metric");lay.addWidget(number)
        values.append(number);metrics.addWidget(frame,0,col)
    v.main.addLayout(metrics)
    v.acciones([("Crear producto",v.nuevo),("Registrar apertura",lambda:v.mov("Apertura",BARRA)),("Trasladar",lambda:v.mov(BARRA)),("Registrar baja",lambda:v.mov(BARRA,"Baja"))])
    header=QHBoxLayout();header.addWidget(label("Conteo por producto","heading"));header.addStretch()
    buscar=QLineEdit();buscar.setPlaceholderText("Buscar producto…");buscar.setMaximumWidth(230);header.addWidget(buscar);v.main.addLayout(header)
    if not rows:
        v.main.addWidget(label("Registre la apertura de barra para comenzar el conteo.","muted"));values[0].setText("0");return
    cols=["Producto","Precio / ud.","Inicial","Disponible","Recibo","Esperado","Contado","Resultado"]
    t=QTableWidget(len(rows),len(cols));t.setHorizontalHeaderLabels(cols);t.verticalHeader().hide();t.setShowGrid(False)
    t.setAlternatingRowColors(True);t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
    t.setMinimumHeight(min(430,55+len(rows)*44));v.main.addWidget(t)
    evals={};inputs={}
    def item(i,k,text):
        cell=QTableWidgetItem(str(text));t.setItem(i,k,cell);return cell
    def refresh(i,p,save=True):
        r=rows[i];a,b=inputs[p];raw=(a.text().strip(),b.text().strip())
        if save:
            db.db.execute("INSERT OR REPLACE INTO borrador_barra VALUES(?,?,?,?)",(j,p,*raw))
        try:
            sold=cantidad(raw[0]) if raw[0] else None
            actual=cantidad(raw[1]) if raw[1] else None
            expected=r["actual"]-sold if sold is not None else None
            diff=actual-expected if actual is not None and expected is not None else None
            status="Pendiente" if diff is None else "Cuadra" if not diff else ("Falta " if diff<0 else "Sobra ")+unidades(abs(diff))
        except ValueError:
            sold=actual=expected=diff=None;status="Revisar dato"
        evals[p]=(sold,actual,diff)
        item(i,5,"—" if expected is None else unidades(expected))
        cell=item(i,7,status)
        from PySide6.QtGui import QColor
        cell.setForeground(QColor("#9C4420" if diff or status=="Revisar dato" else "#19705B" if diff==0 else "#66768A"))
        values[0].setText(str(len(rows)))
        amounts=[valor(evals[r["p"]][0],r["precio"],r["contenido"]) for r in rows if r["p"] in evals and evals[r["p"]][0] is not None]
        values[1].setText(pesos(sum(amounts)) if amounts else "—")
        values[2].setText(str(sum(d not in (None,0) for _,_,d in evals.values())))
    for i,r in enumerate(rows):
        p=r["p"];t.setRowHeight(i,44)
        for k,value in enumerate([r["nombre"],pesos(valor(1000,r["precio"],r["contenido"])),unidades(apertura[p]),unidades(r["actual"])]):item(i,k,value)
        pair=[]
        for k,key in [(4,"recibo"),(6,"fisico")]:
            e=QLineEdit(drafts.get(p,{}).get(key,""));e.setPlaceholderText("—");e.setMaximumWidth(98)
            t.setCellWidget(i,k,e);pair.append(e)
        inputs[p]=pair
        for e in pair:e.textChanged.connect(lambda _,i=i,p=p:refresh(i,p))
        refresh(i,p,False)
    def filtrar(s):
        for i,r in enumerate(rows):t.setRowHidden(i,s.casefold() not in r["nombre"].casefold())
    buscar.textChanged.connect(filtrar)
    foot=QHBoxLayout();foot.addWidget(label("Recibo y contado se guardan al escribir.","muted"));foot.addStretch()
    def cerrar():
        for r in rows:
            if None in evals[r["p"]]:raise ValueError("Complete recibo y conteo de "+r["nombre"]+". Use 0 si corresponde.")
        if QMessageBox.question(v,"Cerrar jornada","¿Guardar el conteo físico como saldo para la siguiente jornada?")==QMessageBox.StandardButton.Yes:
            db.cierre_barra(j,{p:(a,b) for p,(a,b,d) in evals.items()});v.ir("Reportes")
    foot.addWidget(v.accion("Cerrar conteo de barra",cerrar,"primary"));v.main.addLayout(foot)
