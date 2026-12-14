<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.34" styleCategories="Symbology|Labeling">
  <renderer-v2 attr="feature_type" type="categorizedSymbol" symbollevels="0">
    <categories>
      <category value="campus_perimeter" label="Campus Perimeter" symbol="0" render="true"/>
      <category value="building" label="School Building" symbol="1" render="true"/>
      <category value="room_origin" label="Classroom / Floor Origin" symbol="2" render="true"/>
      <category value="exit" label="Exit Gate" symbol="3" render="true"/>
      <category value="assembly_point" label="Assembly Point" symbol="4" render="true"/>
      <category value="evacuation_route" label="Shortest Evacuation Route" symbol="5" render="true"/>
      <category value="water_surface" label="Nearest Water Surface" symbol="6" render="true"/>
    </categories>
    <symbols>
      <symbol name="0" type="fill"><layer class="SimpleFill"><prop k="color" v="52,152,219,35"/><prop k="outline_color" v="41,128,185,255"/><prop k="outline_width" v="0.8"/></layer></symbol>
      <symbol name="1" type="fill"><layer class="SimpleFill"><prop k="color" v="230,126,34,140"/><prop k="outline_color" v="192,57,43,255"/><prop k="outline_width" v="0.6"/></layer></symbol>
      <symbol name="2" type="marker"><layer class="SimpleMarker"><prop k="color" v="155,89,182,255"/><prop k="size" v="3.5"/></layer></symbol>
      <symbol name="3" type="marker"><layer class="SimpleMarker"><prop k="color" v="241,196,15,255"/><prop k="size" v="4"/></layer></symbol>
      <symbol name="4" type="marker"><layer class="SimpleMarker"><prop k="color" v="39,174,96,255"/><prop k="size" v="5"/></layer></symbol>
      <symbol name="5" type="line"><layer class="SimpleLine"><prop k="line_color" v="46,204,113,255"/><prop k="line_width" v="1.2"/></layer></symbol>
      <symbol name="6" type="marker"><layer class="SimpleMarker"><prop k="color" v="0,119,190,255"/><prop k="size" v="5"/></layer></symbol>
    </symbols>
  </renderer-v2>
</qgis>
