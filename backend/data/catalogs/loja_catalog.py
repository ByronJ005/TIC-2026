"""Datos del levantamiento del terminal de Loja. Los horarios sin respaldo son de prueba."""
from dataclasses import dataclass

LOJA, CATAMAYO, CARIAMANGA, NAMBIJA, SANTA, YANTZAZA = 1, 3, 4, 5, 6, 7
OPERATORS = {
    LOJA: "Cooperativa Loja Internacional", 2: "cooperativa loja",
    CATAMAYO: "Catamayo Express", CARIAMANGA: "Union Cariamanga",
    NAMBIJA: "Cooperativa de Transporte Internacional Nambija",
    SANTA: "SANTA", YANTZAZA: "Union Yanzatza",
}
ANT = "ANT 020-DIR-2026, anexo 1"
WEB = "Referencia web Cooperativa Loja, sin coincidencia ANT"
TEST = "Referencia del levantamiento, sin confirmación ANT"


@dataclass(frozen=True)
class Corridor:
    city: str
    km: int
    minutes: int
    stops: str
    fare: str
    departures: dict[int, str]
    source: str = ANT
    owner: int | None = None


SIERRA = "Saraguro|Oña|Cuenca|Azogues|Cañar|Alausí"
COAST = "Catamayo|San Pedro de la Bendita|Chaguarpamba|Balsas|Saracay|Santa Rosa"
EAST = "Sabanilla|Zamora|Cumbaratza|Zumbi"
SOUTH = "Catamayo|Nambacola|Gonzanamá|Cariamanga"
WEST = "Catamayo|San Pedro de la Bendita|Velacruz|Catacocha|El Empalme|Celica"
RURAL = "Catamayo|San Pedro de la Bendita|Las Chinchas"
CENTRAL_TIMES = "08:00 14:15 17:35 19:31 20:35 21:10 22:00"
EAST_TIMES = "05:00 08:01 09:03 10:31 12:31 13:00 17:05 18:03"
UNION_TIMES = "04:30-19:30/60 10:25 13:35 15:20 17:40 20:30 22:15"

# HH:MM-HH:MM/minutos representa un intervalo inclusivo. * indica servicio VIP.
CORRIDORS = [
    Corridor("Quito", 650, 690, "Saraguro|Oña|Cuenca|Riobamba|Ambato|Latacunga", "22.57", {
        LOJA: "08:00 14:15 17:35 19:10 19:31 20:35 21:10 22:00 22:30",
        CARIAMANGA: "19:00", SANTA: "17:00 19:45 22:00"}),
    Corridor("Cuenca", 220, 300, "Saraguro|Oña", "10.78", {
        LOJA: "03:30 08:00 13:30 14:15", SANTA: "06:00 15:00 20:30"}),
    Corridor("Riobamba", 435, 510, SIERRA, "17.00", {
        LOJA: CENTRAL_TIMES, SANTA: "16:00 18:00 20:00 22:30"}, WEB),
    Corridor("Ambato", 500, 570, SIERRA+"|Riobamba", "17.83", {
        LOJA: CENTRAL_TIMES, SANTA: "16:00 18:00 20:00 22:30*"}),
    Corridor("Guayaquil", 405, 480, COAST+"|Camilo Ponce Enríquez", "15.81", {
        LOJA: "00:15 06:30 10:00 13:30 16:00 20:00 21:00 22:00 22:15 23:00 23:30* 23:59",
        NAMBIJA: "21:45"}),
    Corridor("Machala", 237, 300, COAST, "8.77", {
        LOJA: "03:00 07:30 09:02 10:30 11:30 12:30 14:00 15:00 16:00 17:00 18:02 19:29 22:30",
        NAMBIJA: "07:45", YANTZAZA: "05:00 08:00 11:00 14:00 17:00 20:00"}),
    Corridor("Huaquillas", 280, 360, COAST+"|Machala|Arenillas", "8.63", {
        LOJA: "12:20 23:15", YANTZAZA: "09:00"}, ANT+" (sentido Huaquillas a Loja)"),
    Corridor("Zamora", 58, 70, "", "4.31", {
        LOJA: EAST_TIMES+" 05:55", NAMBIJA: "04:00-20:00/60", YANTZAZA: UNION_TIMES}),
    Corridor("Yantzaza", 108, 150, EAST, "5.00", {
        LOJA: EAST_TIMES, NAMBIJA: "04:00-20:00/60", YANTZAZA: UNION_TIMES}, WEB),
    Corridor("El Pangui", 140, 195, EAST+"|Yantzaza|Los Encuentros", "7.00", {
        LOJA: "05:00", NAMBIJA: "05:00-19:00/60", YANTZAZA: "06:00-18:00/120"}, WEB),
    Corridor("Gualaquiza", 180, 240, EAST+"|Yantzaza|Los Encuentros|El Pangui|Bomboiza", "10.06", {
        LOJA: "08:01 12:31", NAMBIJA: "06:00 12:00 16:00", YANTZAZA: "06:45 12:45 17:20"}),
    Corridor("Cariamanga", 108, 150, "Catamayo|Gonzanamá", "5.61", {
        LOJA: "06:00-18:00/30", CARIAMANGA: "05:00-19:30/30"}),
    Corridor("Amaluza", 137, 240, SOUTH+"|Lucero", "8.55", {
        LOJA: "13:00", CARIAMANGA: "04:00 08:00 12:00 15:30 16:00"}),
    Corridor("Macará", 174, 300, SOUTH+"|Utuana|Sozoranga|Sabiango", "10.64", {
        LOJA: "06:00 10:30 14:00 17:00", CARIAMANGA: "05:30 07:00 10:00 14:30"}),
    Corridor("Catacocha", 97, 120, "Catamayo|San Pedro de la Bendita|Velacruz", "4.10", {
        LOJA: "05:00 07:00 09:00 10:01 11:00 12:30 13:01 14:00 15:00 17:00 18:01 19:30",
        CARIAMANGA: "06:00 10:00 13:30 16:00"}),
    Corridor("Celica", 150, 200, WEST.rsplit("|", 1)[0], "8.55", {
        LOJA: "05:00 09:00 11:00 14:00 17:00 19:30", CARIAMANGA: "06:00 10:00 13:30 16:00"}),
    Corridor("Alamor", 190, 250, WEST+"|Pindal", "10.64", {
        LOJA: "09:00 14:00 19:30"}, owner=LOJA),
    Corridor("Zapotillo", 230, 300, WEST+"|Pindal", "14.16", {
        LOJA: "05:00 11:00 17:00", CARIAMANGA: "06:00 10:00 13:30 16:00"}),
    Corridor("Catamayo", 37, 50, "", "1.87", {CATAMAYO: "05:30-20:30/15"}),
    Corridor("San Pedro de la Bendita", 52, 70, "Villonaco|Catamayo", "2.44", {
        CATAMAYO: "05:30-19:30/60"}),
    Corridor("El Cisne", 71, 105, RURAL, "4.25", {CATAMAYO: "06:30-18:30/60"},
             "Referencia de romería, Chinchipe Hoy 10/08/2026, sin confirmación ANT"),
    Corridor("Buena Vista", 85, 130, "Catamayo|San Pedro de la Bendita|Velacruz", "4.00", {
        CATAMAYO: "15:30"}, TEST, CATAMAYO),
    Corridor("Zambi", 76, 110, RURAL, "4.10", {CATAMAYO: "07:00 15:00"},
             "Referencia ANT Zambi figura en Saraguro, cantón sin confirmar"),
    Corridor("Guayquichuma", 104, 150, RURAL+"|Zambi", "4.00", {CATAMAYO: "06:30 14:30"}, TEST),
]
