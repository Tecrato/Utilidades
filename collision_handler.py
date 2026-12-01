import math
from typing import Optional, Tuple, TypedDict

from .maths import left_top_width_height, Rect, rect_collision


"Recomendaciones:"
"Si es posible añadir el rect al sistema, usar solo get_collides_of_external_rect() es mas costoso para la CPU"
""


class ObjectInfo(TypedDict):
    rect: Rect
    additional_info: dict
    zones: set[tuple[int,int]]
    

class Zone_node:
    def __init__(self, left, top, width, height):
        self.rect: Rect = Rect(left, top, width, height)
        self.objs: set[str|int] = set()
    def get_objs_ids(self) -> set[str|int]:
        return self.objs
    def __str__(self) -> str:
        return f"Zone_node(pos={self.rect.left},{self.rect.top}, objs={len(self.objs)})"
    def __repr__(self) -> str:
        return self.__str__()


class Collision_handler:
    def __init__(self, zone_size: Tuple[int,int], node_size: int):
        self.zone_size: Tuple[int,int] = zone_size
        self.node_size: int = node_size
        self.num_nodes: Tuple[int,int] = (math.ceil(self.zone_size[0]/self.node_size),math.ceil(self.zone_size[1]/self.node_size))

        self.objects: dict[str|int|float,ObjectInfo] = {}

        self.zone_matrix: list[list[Zone_node]] = []
        self.generate_zone_matrix()

    def generate_zone_matrix(self):
        self.zone_matrix.clear()

        for y in range(self.num_nodes[1]):
            l: list[Zone_node] = []
            for x in range(self.num_nodes[0]):
                top = self.node_size*y
                left = self.node_size*x
                n = Zone_node(left, top, self.node_size, self.node_size)
                l.append(n)
            self.zone_matrix.append(l.copy())

    def clear(self):
        for y in self.zone_matrix:
            for x in y:
                x.objs.clear()
        self.objects.clear()

    def get_zones_matrix_number_in(self, rect: Rect):
        row_min = max(0, rect.top // self.node_size)
        row_max = min(self.num_nodes[1] - 1, (rect.top + rect.height - 1) // self.node_size)
        col_min = max(0, rect.left // self.node_size)
        col_max = min(self.num_nodes[0] - 1, (rect.left + rect.width - 1) // self.node_size)
        return row_min, row_max, col_min, col_max
    
    def add_element(self, id_obj, rect: left_top_width_height, additional_info: Optional[dict] = None, **kwargs):
        if additional_info is None:
            additional_info = {}
        rect = Rect(*rect)


        row_min, row_max, col_min, col_max = self.get_zones_matrix_number_in(rect)

        zones = set()
        for y in range(int(row_min), int(row_max) + 1):
            for x in range(int(col_min), int(col_max) + 1):
                self.zone_matrix[y][x].objs.add(id_obj)
                zones.add((x, y))

        self.objects[id_obj] = {"rect": rect, "additional_info": additional_info, "zones": zones}


    def del_element(self,id_obj):
        for zone in self.objects[id_obj]["zones"]:
            self.zone_matrix[zone[1]][zone[0]].objs.discard(id_obj)
        return self.objects.pop(id_obj)

    def filter_objects(self, filter_func):
        return {k: v for k, v in self.objects.items() if filter_func(v)}

    def del_objects_with_filter_func(self, filter_func):
        objs_to_delete = []
        for k, v in self.objects.items():
            if filter_func(v):
                objs_to_delete.append(k)
        for k in objs_to_delete:
            self.del_element(k)

    def update_element(self, id_obj, rect) -> bool:
        """Mueve un objeto. Si sigue en las mismas celdas, no toca el índice."""
        obj = self.objects[id_obj]
        nuevo = Rect(*rect)
        row_min, row_max, col_min, col_max = self.get_zones_matrix_number_in(nuevo)
        zonas_nuevas = {
            (x, y)
            for y in range(int(row_min), int(row_max) + 1)
            for x in range(int(col_min), int(col_max) + 1)
        }

        if zonas_nuevas == obj["zones"]:        # el caso mayoritario: mismo sitio
            obj["rect"] = nuevo                 # una asignación, sin sets ni dicts
            return False

        for (x, y) in obj["zones"] - zonas_nuevas:      # sale de estas celdas
            self.zone_matrix[y][x].objs.discard(id_obj)
        for (x, y) in zonas_nuevas - obj["zones"]:      # entra en estas
            self.zone_matrix[y][x].objs.add(id_obj)
        obj["rect"] = nuevo
        obj["zones"] = zonas_nuevas
        return True


    def move_obj(self, id_obj, r):
        return self.update_element(id_obj, r)

    def get_all_zones_rects(self):
        "Return : gets all zones rects"
        lista = []
        for y in self.zone_matrix:
            for x in y:
                lista.append(x.rect)
        return lista

    def get_all_objects(self):
        "Return : gets all objects"
        return self.objects.values()

    def get_zones_rect_in(self, id_obj):
        "Return : gets zones colliding with the element"
        lista = set()
        for zone in self.objects[id_obj]["zones"]:
            lista.add(self.zone_matrix[zone[1]][zone[0]].rect)
        return lista

    def get_rects_in_zone(self, id_obj) -> set:
        "Return : the list of blocks in the zones collinding"

        zones = self.objects[id_obj]["zones"]
        lista = set()
        for zone in zones:
            for obj in self.zone_matrix[zone[1]][zone[0]].objs:
                if obj != id_obj:
                    lista.add(self.objects[obj]["rect"])
        return lista

    def get_objects_in_zone(self, id_obj) -> set:
        "Return : the list of objects in the zones collinding"

        zones = self.objects[id_obj]["zones"]
        lista = set()
        for zone in zones:
            for obj in self.zone_matrix[zone[1]][zone[0]].objs:
                if obj != id_obj:
                    lista.add(obj)
        return lista

    def get_collides(self, id_obj):
        "Return : the list of colliding elements"
        objs = self.get_objects_in_zone(id_obj)
        lista = set()
        for obj in objs:
            if rect_collision(self.objects[id_obj]["rect"], self.objects[obj]["rect"]):
                lista.add(obj)
        return lista

    def get_collides_of_external_rect(self, rect):
        rect = Rect(*rect)
        row_min, row_max, col_min, col_max = self.get_zones_matrix_number_in(rect)
        lista = set()
        for y in range(int(row_min), int(row_max) + 1):
            for x in range(int(col_min), int(col_max) + 1):
                for obj in self.zone_matrix[y][x].objs:
                    if rect_collision(rect, self.objects[obj]["rect"]):
                        lista.add(obj)
        return lista

    def __getitem__(self, key):
        return self.objects[key]
    def __len__(self):
        return len(self.objects)