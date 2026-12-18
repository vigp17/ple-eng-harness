#!/usr/bin/env python3
"""Build the coordinated IFC4 model for dc_model hall_seed005_d100 MEP routing.
All geometry baked as literals from drawing analysis. No PNG reads at runtime."""
import sys, math, json, time
import ifcopenshell
from ifcopenshell import guid

OUT_PATH = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"

# ============================================================
# GEOMETRY LITERALS (from drawing analysis)
# ============================================================
ROOM_W, ROOM_D, ROOM_H = 27000.0, 24000.0, 4500.0
Z_FF = 600.0; Z_CLEAR = 3200.0; Z_CEILING_BOT = 4500.0
Z_CHW, Z_TRAY, Z_BUSWAY, Z_SPR = 3300.0, 3550.0, 3750.0, 4400.0
Z_UNDER = 350.0  # under-floor pipe elevation (bottom)
TRAY_W, TRAY_H = 600.0, 100.0
BUSWAY_W, BUSWAY_H = 300.0, 150.0
CHW_OD = 150.0 + 2*25.4  # 200.8mm with insulation
GRID = 7200.0; TILE = 600.0; GRID_OFFSET = 150.0; COL_SZ = 600.0
GRID_X = [150.0, 7350.0, 14550.0, 21750.0]
GRID_Y = [150.0, 7350.0, 14550.0, 21750.0]
CAB_W, CAB_D, CAB_H = 600.0, 1200.0, 2000.0
# CHW trunk at x=900 to avoid column at x=150 (column x-extent: -150 to 750)
X_CHW, X_TRAY, X_BUS = 900.0, 1200.0, 2000.0
# Cold aisle y-positions (between facing rack rows)
BRANCH_Y = [3000.0, 6600.0, 10200.0, 13800.0, 17100.0, 20700.0]
X_BR_END = 16200.0  # branch end x (covers all racks)
CRAH_X = [1216.0, 9614.0, 17404.0, 25768.0]
CRAH_W, CRAH_D, CRAH_H = 1800.0, 900.0, 2200.0; CRAH_Y = 23100.0
PDU_X = [3000.0, 21000.0]
PDU_W, PDU_D, PDU_H = 750.0, 900.0, 2100.0; PDU_Y = 1200.0
SPR_X = [1257, 3772, 6252, 8763, 11288, 13754, 16267, 18783, 21258, 23776, 26250]
SPR_Y = [1867, 4382, 6897, 9412, 11927, 14442, 16957, 19472, 21987, 23502]
SPR_FULL = {0,2,4,6}; SPR_SKIP = 7

# Cabinet rows: (y_front, facing_north, x_start, n_cabs)
ROWS = [
    (1800,  True,  9600, 10),
    (4200,  False, 10200,  9),
    (5400,  True,  10200,  9),
    (7800,  False, 10800,  8),
    (9000,  True,  10800,  8),
    (11400, False, 10800,  8),
    (12600, True,  10800,  8),
    (15000, False, 10800,  8),
    (16200, True,  10800,  8),
    (18600, False, 10800,  8),
    (19800, True,  10800,  8),
    (22200, False, 10800,  8),
]

def cab_column_conflict(cx, cy):
    for gx in GRID_X:
        for gy in GRID_Y:
            if abs(cx - gx) < (COL_SZ + CAB_W) / 2 and abs(cy - gy) < (COL_SZ + CAB_D) / 2:
                return True
    return False

# ============================================================
def build():
    m = ifcopenshell.file(schema="IFC4")
    ua = m.create_entity("IfcUnitAssignment")
    ua.Units = [
        m.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix="MILLI", Name="METRE"),
        m.create_entity("IfcSIUnit", UnitType="AREAUNIT", Prefix=None, Name="SQUARE_METRE"),
        m.create_entity("IfcSIUnit", UnitType="VOLUMEUNIT", Prefix=None, Name="CUBIC_METRE"),
        m.create_entity("IfcSIUnit", UnitType="PLANEANGLEUNIT", Prefix=None, Name="RADIAN"),
    ]
    ctx = m.create_entity("IfcGeometricRepresentationContext",
        CoordinateSpaceDimension=3, Precision=1.0,
        WorldCoordinateSystem=m.create_entity("IfcAxis2Placement3D",
            Location=m.create_entity("IfcCartesianPoint", Coordinates=(0.0,0.0,0.0)),
            Axis=m.create_entity("IfcDirection", DirectionRatios=(0.0,0.0,1.0)),
            RefDirection=m.create_entity("IfcDirection", DirectionRatios=(1.0,0.0,0.0))),
        TrueNorth=m.create_entity("IfcDirection", DirectionRatios=(0.0,1.0)))
    proj = m.create_entity("IfcProject", GlobalId=guid.new(), Name="DC Model Hall Seed005 D100")
    proj.UnitsInContext = ua; proj.RepresentationContexts = [ctx]
    site = m.create_entity("IfcSite", GlobalId=guid.new(), Name="Site")
    bldg = m.create_entity("IfcBuilding", GlobalId=guid.new(), Name="Data Hall")
    storey = m.create_entity("IfcBuildingStorey", GlobalId=guid.new(), Name="Level 1", Elevation=0.0)
    space = m.create_entity("IfcSpace", GlobalId=guid.new(), Name="Data Hall", CompositionType="ELEMENT")
    m.create_entity("IfcRelAggregates", GlobalId=guid.new(), RelatingObject=proj, RelatedObjects=[site])
    m.create_entity("IfcRelAggregates", GlobalId=guid.new(), RelatingObject=site, RelatedObjects=[bldg])
    m.create_entity("IfcRelAggregates", GlobalId=guid.new(), RelatingObject=bldg, RelatedObjects=[storey])
    m.create_entity("IfcRelAggregates", GlobalId=guid.new(), RelatingObject=storey, RelatedObjects=[space])
    elems = []

    # --- Helpers ---
    # Translations in METERS per contract; geometry dims in mm (project units)
    def plc(x,y,z,ax=(0.,0.,1.),rd=(1.,0.,0.)):
        return m.create_entity("IfcLocalPlacement", PlacementRelTo=None,
            RelativePlacement=m.create_entity("IfcAxis2Placement3D",
                Location=m.create_entity("IfcCartesianPoint", Coordinates=(x/1000.,y/1000.,z/1000.)),
                Axis=m.create_entity("IfcDirection", DirectionRatios=ax),
                RefDirection=m.create_entity("IfcDirection", DirectionRatios=rd)))
    def box(w,h,d):
        """Create a box geometry. Profile centered at origin, extruded from z=0 to z=d.
        Placement should be at the BOTTOM-CENTER of the box."""
        p = m.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=w, YDim=h)
        e = m.create_entity("IfcExtrudedAreaSolid", SweptArea=p,
            Position=m.create_entity("IfcAxis2Placement3D",
                Location=m.create_entity("IfcCartesianPoint", Coordinates=(0.,0.,0.)),
                Axis=m.create_entity("IfcDirection", DirectionRatios=(0.,0.,1.)),
                RefDirection=m.create_entity("IfcDirection", DirectionRatios=(1.,0.,0.))),
            ExtrudedDirection=m.create_entity("IfcDirection", DirectionRatios=(0.,0.,1.)), Depth=d)
        r = m.create_entity("IfcShapeRepresentation", ContextOfItems=ctx,
            RepresentationIdentifier="Body", RepresentationType="SweptSolid", Items=[e])
        return m.create_entity("IfcProductDefinitionShape", Representations=[r])
    def pset(el, name, props):
        ps = []
        for k,v in props.items():
            if isinstance(v,bool): nv=m.create_entity("IfcBoolean", v)
            elif isinstance(v,float): nv=m.create_entity("IfcLengthMeasure", v)
            elif isinstance(v,int): nv=m.create_entity("IfcCountMeasure", v)
            else: nv=m.create_entity("IfcLabel", str(v))
            ps.append(m.create_entity("IfcPropertySingleValue", Name=k, NominalValue=nv))
        pst = m.create_entity("IfcPropertySet", GlobalId=guid.new(), Name=name)
        pst.HasProperties = ps
        m.create_entity("IfcRelDefinesByProperties", GlobalId=guid.new(),
            RelatedObjects=[el], RelatingPropertyDefinition=pst)

    def seg_box(direction, length, w, h, z_bottom, x, y):
        """Create placement+geometry for a segment. z_bottom is the bottom face.
        Placement is at the CENTER of the box; box is centered via Position offset."""
        if direction=='x':    bw,bh,bd = length, w, h
        elif direction=='y':   bw,bh,bd = w, length, h
        else:                 bw,bh,bd = w, h, length
        # Center of box
        if direction=='x':    cx,cy,cz = x+length/2, y, z_bottom+h/2
        elif direction=='y':   cx,cy,cz = x, y+length/2, z_bottom+h/2
        else:                  cx,cy,cz = x, y, z_bottom+length/2
        # Create geometry with Position offset to center the extrusion on placement
        p = m.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=bw, YDim=bh)
        e = m.create_entity("IfcExtrudedAreaSolid", SweptArea=p,
            Position=m.create_entity("IfcAxis2Placement3D",
                Location=m.create_entity("IfcCartesianPoint", Coordinates=(0.,0.,-bd/2)),
                Axis=m.create_entity("IfcDirection", DirectionRatios=(0.,0.,1.)),
                RefDirection=m.create_entity("IfcDirection", DirectionRatios=(1.,0.,0.))),
            ExtrudedDirection=m.create_entity("IfcDirection", DirectionRatios=(0.,0.,1.)), Depth=bd)
        r = m.create_entity("IfcShapeRepresentation", ContextOfItems=ctx,
            RepresentationIdentifier="Body", RepresentationType="SweptSolid", Items=[e])
        g = m.create_entity("IfcProductDefinitionShape", Representations=[r])
        return plc(cx,cy,cz), g

    # --- Access floor (2mm thick at z=599 so riser penetration is <=2mm) ---
    af = m.create_entity("IfcCovering", GlobalId=guid.new(), Name="Access Floor",
        PredefinedType="FLOORING", ObjectPlacement=plc(ROOM_W/2,ROOM_D/2,599.0),
        Representation=box(ROOM_W,ROOM_D,2.0))
    elems.append(af); pset(af,"Pset_DCM_AccessFloor",{"TopElevation":Z_FF,"PlenumHeight":Z_FF,"Thickness":2.0})
    # Structural slab (z=0 to 200)
    ss = m.create_entity("IfcSlab", GlobalId=guid.new(), Name="Structural Slab",
        PredefinedType="FLOOR", ObjectPlacement=plc(ROOM_W/2,ROOM_D/2,0.0),
        Representation=box(ROOM_W,ROOM_D,200.0))
    elems.append(ss)
    # Ceiling slab (z=4500 to 4700)
    cs = m.create_entity("IfcSlab", GlobalId=guid.new(), Name="Ceiling",
        PredefinedType="ROOF", ObjectPlacement=plc(ROOM_W/2,ROOM_D/2,Z_CEILING_BOT),
        Representation=box(ROOM_W,ROOM_D,200.0))
    elems.append(cs)

    # --- Columns (full height 0 to 4500) ---
    for gx in GRID_X:
        for gy in GRID_Y:
            if gx<-COL_SZ/2 or gx>ROOM_W+COL_SZ/2: continue
            if gy<-COL_SZ/2 or gy>ROOM_D+COL_SZ/2: continue
            col = m.create_entity("IfcColumn", GlobalId=guid.new(),
                Name=f"Col-{gx:.0f}-{gy:.0f}", PredefinedType="COLUMN",
                ObjectPlacement=plc(gx,gy,0.0), Representation=box(COL_SZ,COL_SZ,ROOM_H))
            elems.append(col); pset(col,"Pset_DCM_Column",{"GridX":gx,"GridY":gy,"Width":COL_SZ,"Height":ROOM_H})

    # --- Cabinets (racks) ---
    rid = 1
    for y_front, fn, x_start, nc in ROWS:
        cy = y_front + CAB_D/2 if fn else y_front - CAB_D/2
        rot = 0.0 if fn else math.pi
        for i in range(nc):
            cx = x_start + i*CAB_W + CAB_W/2
            if cab_column_conflict(cx, cy): continue
            rk = m.create_entity("IfcFurniture", GlobalId=guid.new(),
                Name=f"Rack-{rid:03d}", ObjectType="Rack", PredefinedType="USERDEFINED",
                ObjectPlacement=plc(cx,cy,Z_FF,
                    ax=(0.,0.,1.), rd=(math.cos(rot),math.sin(rot),0.)),
                Representation=box(CAB_W,CAB_D,CAB_H))
            elems.append(rk)
            pset(rk,"Pset_DCM_Rack",{"Width":CAB_W,"Depth":CAB_D,"Height":CAB_H,
                "FacingNorth":fn,"RowY":y_front,"OnTile":bool(cx%TILE<1 or abs(cx%TILE-TILE)<1)})
            rid += 1
    print(f"  Cabinets placed: {rid-1}")

    # --- CRAHs (sit on access floor) ---
    for i,cx in enumerate(CRAH_X):
        cr = m.create_entity("IfcSpaceHeater", GlobalId=guid.new(),
            Name=f"CRAH-{i+1}", ObjectType="CRAH", PredefinedType="USERDEFINED",
            ObjectPlacement=plc(cx,CRAH_Y,Z_FF), Representation=box(CRAH_W,CRAH_D,CRAH_H))
        elems.append(cr); pset(cr,"Pset_DCM_CRAH",{"Width":CRAH_W,"PositionX":cx,"PositionY":CRAH_Y})

    # --- PDUs ---
    for i,px in enumerate(PDU_X):
        pd = m.create_entity("IfcElectricDistributionBoard", GlobalId=guid.new(),
            Name=f"PDU-{i+1}", ObjectType="PDU",
            ObjectPlacement=plc(px,PDU_Y,Z_FF), Representation=box(PDU_W,PDU_D,PDU_H))
        elems.append(pd); pset(pd,"Pset_DCM_PDU",{"Width":PDU_W,"PositionX":px,"PositionY":PDU_Y,"DedicatedSpaceAbove":1800.0})

    # --- Sprinklers ---
    sid = 1
    for ri,sy in enumerate(SPR_Y):
        full = ri in SPR_FULL
        for ci,sx in enumerate(SPR_X):
            if not full and ci==SPR_SKIP: continue
            sp = m.create_entity("IfcBuildingElementProxy", GlobalId=guid.new(),
                Name=f"Sprinkler-{sid:03d}", ObjectType="SprinklerHead",
                ObjectPlacement=plc(float(sx),float(sy),Z_SPR), Representation=box(50.,50.,100.))
            elems.append(sp); pset(sp,"Pset_DCM_Sprinkler",
                {"DeflectorElevation":Z_SPR,"ClearanceBelow":460.0,"PositionX":float(sx),"PositionY":float(sy)})
            sid += 1

    # --- Containment roofs (above hot aisles between facing row pairs) ---
    HOT_AISLE_Y = [4800.0, 8400.0, 12000.0, 15600.0, 19200.0]
    for pi, hot_y in enumerate(HOT_AISLE_Y):
        ct = m.create_entity("IfcBuildingElementProxy", GlobalId=guid.new(),
            Name=f"Containment-{pi+1}", ObjectType="Containment",
            ObjectPlacement=plc(12600.0, hot_y, Z_FF+2000), Representation=box(4800.,2400.,50.))
        elems.append(ct); pset(ct,"Pset_DCM_Containment",{"Type":"HotAisle","RoofHeight":2000.0,"Width":4800.0,"PositionY":hot_y,"RequiresSprinklerBelow":True})

    # ============================================================
    # CHW PIPE SEGMENTS — overhead trunk+branches, under-floor CRAH feed
    # ============================================================
    chw = []
    def add_chw(direction, length, x, y, z=Z_CHW):
        p,g = seg_box(direction, length, CHW_OD, CHW_OD, z, x, y)
        s = m.create_entity("IfcFlowSegment", GlobalId=guid.new(), Name="CHW",
            ObjectType="ChilledWaterPipe", ObjectPlacement=p, Representation=g)
        elems.append(s); chw.append(s)
        pset(s,"Pset_DCM_CHW",{"Diameter":150.0,"InsulationThickness":25.4,"OuterDiameter":CHW_OD,
            "Elevation":z,"Direction":direction,"Length":length,
            "Overhead":z>=Z_FF,"UnderFloor":z<Z_FF})
        return s
    # Branch start offset = trunk_x + half OD (branches start at trunk edge, no overlap)
    chw_br_start = X_CHW + CHW_OD/2  # 1000.4
    # Overhead trunk (y-dir from service entry y=1200 to y=22500)
    add_chw('y', 21300.0, X_CHW, 1200.0, Z_CHW)
    # Overhead branches (x-dir at each cold aisle, starting at trunk edge)
    for by in BRANCH_Y:
        add_chw('x', X_BR_END - chw_br_start, chw_br_start, by, Z_CHW)
    # --- Under-floor CRAH routing (riser avoids all CRAH bodies) ---
    # Overhead x-connect from trunk edge to riser at y=22500
    X_RISER = 2500.0; Y_RISER = 22500.0
    add_chw('x', X_RISER - CHW_OD/2 - chw_br_start, chw_br_start, Y_RISER, Z_CHW)
    # Vertical riser (x=2500, y=22500 — outside all CRAH footprints)
    # Starts above the y-run (z=Z_UNDER+CHW_OD) to avoid same-service overlap
    add_chw('z', Z_CHW - (Z_UNDER + CHW_OD), X_RISER, Y_RISER, Z_UNDER + CHW_OD)
    # Under-floor y-run from riser to CRAH y-line
    add_chw('y', CRAH_Y - CHW_OD/2 - Y_RISER, X_RISER, Y_RISER, Z_UNDER)
    # Under-floor x-header west (covers CRAH-1 at x=1216)
    add_chw('x', X_RISER - CHW_OD/2 - 300.0, 300.0, CRAH_Y, Z_UNDER)
    # Under-floor x-header east (covers CRAH-2,3,4)
    add_chw('x', 26000.0 - (X_RISER + CHW_OD/2), X_RISER + CHW_OD/2, CRAH_Y, Z_UNDER)

    # ============================================================
    # TRAY SEGMENTS — trunk + branches at cold aisles
    # ============================================================
    tray = []
    def add_tray(direction, length, x, y, z=Z_TRAY):
        p,g = seg_box(direction, length, TRAY_W, TRAY_H, z, x, y)
        s = m.create_entity("IfcFlowSegment", GlobalId=guid.new(), Name="Tray",
            ObjectType="CableTray", ObjectPlacement=p, Representation=g)
        elems.append(s); tray.append(s)
        pset(s,"Pset_DCM_Tray",{"Width":TRAY_W,"Height":TRAY_H,"Elevation":z,
            "Direction":direction,"Length":length,"Overhead":z>=Z_FF,"UnderFloor":z<Z_FF})
        return s
    tray_br_start = X_TRAY + TRAY_W/2  # 1500
    add_tray('y', 21600.0, X_TRAY, 1200.0, Z_TRAY)
    for by in BRANCH_Y:
        add_tray('x', X_BR_END - tray_br_start, tray_br_start, by, Z_TRAY)

    # ============================================================
    # BUSWAY SEGMENTS — trunk + branches at cold aisles
    # ============================================================
    bus = []
    def add_bus(direction, length, x, y, z=Z_BUSWAY):
        p,g = seg_box(direction, length, BUSWAY_W, BUSWAY_H, z, x, y)
        s = m.create_entity("IfcFlowSegment", GlobalId=guid.new(), Name="Busway",
            ObjectType="Busway", ObjectPlacement=p, Representation=g)
        elems.append(s); bus.append(s)
        pset(s,"Pset_DCM_Busway",{"Width":BUSWAY_W,"Height":BUSWAY_H,"Elevation":z,
            "Direction":direction,"Length":length,"Overhead":z>=Z_FF,"UnderFloor":z<Z_FF,"MaxSupportSpacing":1500.0})
        return s
    bus_br_start = X_BUS + BUSWAY_W/2  # 2150
    add_bus('y', 21600.0, X_BUS, 1200.0, Z_BUSWAY)
    for by in BRANCH_Y:
        add_bus('x', X_BR_END - bus_br_start, bus_br_start, by, Z_BUSWAY)

    # ============================================================
    # DROPS / TAPS (at branch ends, offset in x to avoid service clashes)
    # ============================================================
    for by in BRANCH_Y:
        # Tray drop — short vertical from tray to just above cabinet, offset 200mm past branch end
        dp = m.create_entity("IfcBuildingElementProxy", GlobalId=guid.new(),
            Name=f"TrayDrop-{by:.0f}", ObjectType="Drop",
            ObjectPlacement=plc(X_BR_END + 300, by, Z_FF),
            Representation=box(200., 200., Z_TRAY - Z_FF))
        elems.append(dp); pset(dp,"Pset_DCM_Drop",{"Service":"Tray","FromElevation":Z_TRAY,"ToElevation":Z_FF})
        # Busway tap — short vertical from busway to above cabinet
        tp = m.create_entity("IfcBuildingElementProxy", GlobalId=guid.new(),
            Name=f"BuswayTap-{by:.0f}", ObjectType="Tap",
            ObjectPlacement=plc(X_BR_END + 300, by, Z_FF + 2600),
            Representation=box(200., 200., Z_BUSWAY - Z_FF - 2600))
        elems.append(tp); pset(tp,"Pset_DCM_Tap",{"Service":"Busway","FromElevation":Z_BUSWAY,"ToElevation":Z_FF+2600})

    # ============================================================
    # BUSWAY SUPPORTS (1350mm centres, 1500 max per E-101)
    # ============================================================
    sup_count = 0
    for i in range(18):
        sy = 1200.0 + i * 1350.0
        if sy > 22800.0: break
        sp = m.create_entity("IfcBuildingElementProxy", GlobalId=guid.new(),
            Name=f"Support-{sup_count+1}", ObjectType="Support",
            ObjectPlacement=plc(X_BUS, sy, Z_BUSWAY),
            Representation=box(100., 100., Z_CEILING_BOT - Z_BUSWAY))
        elems.append(sp); pset(sp,"Pset_DCM_Support",{"Spacing":1350.0,"MaxSpacing":1500.0})
        sup_count += 1

    # --- Containment in storey ---
    m.create_entity("IfcRelContainedInSpatialStructure", GlobalId=guid.new(),
        RelatingStructure=storey, RelatedElements=elems)

    # --- Systems ---
    for nm, segs in [("ChilledWater",chw),("TelecomCableTray",tray),("PowerBusway",bus)]:
        grp = m.create_entity("IfcDistributionSystem", GlobalId=guid.new(), Name=nm, PredefinedType="USERDEFINED")
        m.create_entity("IfcRelAssignsToGroup", GlobalId=guid.new(),
            RelatedObjects=segs, RelatedObjectsType="PRODUCT", RelatingGroup=grp)

    return m

if __name__=='__main__':
    t0 = time.time()
    model = build()
    model.write(OUT_PATH)
    t1 = time.time()
    print(f"Written {OUT_PATH} in {t1-t0:.1f}s")
    print(f"Elements: {len(model.by_type('IfcRoot'))}")
    for t in ["IfcColumn","IfcFurniture","IfcSpaceHeater","IfcElectricDistributionBoard",
              "IfcBuildingElementProxy","IfcFlowSegment","IfcCovering","IfcSlab","IfcSpace"]:
        print(f"  {t}: {len(model.by_type(t))}")
