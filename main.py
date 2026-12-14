import hashlib
import json
import os
import random
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

Window.clearcolor = (0.06, 0.07, 0.09, 1)

RARITY_TEXT = {
    "Rare": "[color=3B82F6]Rare[/color]",
    "Epic": "[color=A855F7]Epic[/color]",
    "Legendary": "[color=EC4899]Legendary[/color]",
    "Arcane": "[color=EF4444]Arcane[/color]",
    "Nameless": "[color=F59E0B]Nameless[/color]",
}

DEFAULT_STICKERS = [
    {"name": "Gold Skull", "collection": "2 Years", "price": 4500.0},
    {"name": "Charming", "collection": "Fable", "price": 1200.0},
    {"name": "Dragon", "collection": "Origin", "price": 3800.0},
    {"name": "V2", "collection": "Competitive", "price": 950.0},
    {"name": "Pro", "collection": "Competitive", "price": 620.0},
    {"name": "Headshot", "collection": "Furious", "price": 410.0},
    {"name": "Nice Skill", "collection": "Rival", "price": 320.0},
    {"name": "King", "collection": "Origin", "price": 1850.0},
    {"name": "Samurai", "collection": "Scorpion", "price": 540.0},
    {"name": "Kitsune", "collection": "Legends", "price": 780.0},
    {"name": "Phoenix", "collection": "Revival", "price": 290.0},
    {"name": "Biohazard", "collection": "Project Z9", "price": 190.0},
    {"name": "Cyber", "collection": "Cyberpunk", "price": 140.0},
    {"name": "Hype", "collection": "New Year 2021", "price": 85.0},
    {"name": "Breeze", "collection": "Sharp", "price": 45.0},
]

SAMPLE_SKINS = [
    ('AKR "Carbon"', "Rare"),
    ('AKR "Necromancer"', "Arcane"),
    ('AKR "Treasure Hunter"', "Arcane"),
    ('M4 "Samurai"', "Arcane"),
    ('AWM "Sport V2"', "Arcane"),
    ('AWM "Genesis"', "Arcane"),
    ('Desert Eagle "Dragon Glass"', "Arcane"),
    ('G22 "Nest"', "Legendary"),
    ('USP "Stone Cold"', "Epic"),
    ('F/S "Venom"', "Legendary"),
]


@dataclass
class StickerItem:
    name: str
    collection: str
    price: float


@dataclass
class MarketLot:
    skin_name: str
    rarity: str
    price: float
    stickers: List[StickerItem]
    is_stattrack: bool = False
    found_at: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
    raw_id: Optional[str] = None

    @property
    def sticker_count(self) -> int:
        return len(self.stickers)

    @property
    def total_sticker_value(self) -> float:
        return round(sum(s.price for s in self.stickers), 2)

    @property
    def value_multiplier(self) -> float:
        if self.price <= 0:
            return 0.0
        return round(self.total_sticker_value / self.price, 2)

    @property
    def net_value_diff(self) -> float:
        return round(self.total_sticker_value - self.price, 2)

    @property
    def unique_hash(self) -> str:
        if self.raw_id:
            return self.raw_id
        sticker_str = "|".join(sorted(s.name for s in self.stickers))
        payload = f"{self.skin_name}_{self.rarity}_{self.is_stattrack}_{self.price}_{sticker_str}"
        return hashlib.md5(payload.encode("utf-8")).hexdigest()


class StickerDatabase:
    def __init__(self, db_path: str = "stickers_db.json"):
        self.db_path = db_path
        self.stickers: Dict[str, StickerItem] = {}
        self.load()

    def load(self):
        if not os.path.exists(self.db_path):
            self._create_default()
        try:
            with open(self.db_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.stickers = {
                item["name"]: StickerItem(
                    name=item["name"],
                    collection=item.get("collection", "Custom"),
                    price=float(item["price"]),
                )
                for item in data
            }
        except Exception:
            self._create_default()

    def _create_default(self):
        with open(self.db_path, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_STICKERS, f, ensure_ascii=False, indent=2)
        self.load()

    def save(self):
        data = [
            {"name": s.name, "collection": s.collection, "price": s.price}
            for s in sorted(self.stickers.values(), key=lambda x: x.price, reverse=True)
        ]
        with open(self.db_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def upsert_sticker(self, name: str, collection: str, price: float):
        clean_name = name.strip()
        if not clean_name:
            return
        self.stickers[clean_name] = StickerItem(
            name=clean_name,
            collection=collection.strip() or "Custom",
            price=round(float(price), 2),
        )
        self.save()

    def get_all(self) -> List[StickerItem]:
        return sorted(self.stickers.values(), key=lambda x: x.price, reverse=True)


class SO2TrackerApp(App):
    def build(self):
        self.title = "SO2 Sticker Sniper"
        app_dir = self.user_data_dir or "."
        os.makedirs(app_dir, exist_ok=True)
        self.db = StickerDatabase(os.path.join(app_dir, "stickers_db.json"))

        self.running = False
        self.seen_hashes = set()
        self.scanned = 0
        self.found = 0

        root = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))

        header = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        header.add_widget(Label(
            text="[b][color=F59E0B]SO2 STICKER SNIPER[/color][/b]",
            markup=True, font_size="18sp", halign="left", valign="middle"
        ))
        self.status_lbl = Label(
            text="[color=EF4444]СТОП[/color] | 0/0",
            markup=True, font_size="13sp", halign="right", valign="middle"
        )
        header.add_widget(self.status_lbl)
        root.add_widget(header)

        nav = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        self.btn_feed = Button(text="Лента лотов", background_color=(0.23, 0.51, 0.96, 1))
        self.btn_db = Button(text="База наклеек", background_color=(0.18, 0.21, 0.28, 1))
        self.btn_feed.bind(on_press=lambda *_: self.show_screen("feed"))
        self.btn_db.bind(on_press=lambda *_: self.show_screen("db"))
        nav.add_widget(self.btn_feed)
        nav.add_widget(self.btn_db)
        root.add_widget(nav)

        self.content = BoxLayout()
        root.add_widget(self.content)

        self._build_feed_screen()
        self._build_db_screen()
        self.show_screen("feed")

        threading.Thread(target=self._worker_loop, daemon=True).start()
        return root

    def _build_feed_screen(self):
        self.feed_box = BoxLayout(orientation="vertical", spacing=dp(8))

        filters = GridLayout(cols=2, size_hint_y=None, height=dp(120), spacing=dp(6))
        self.max_price_in = TextInput(text="1000", hint_text="Макс. цена G", multiline=False, input_filter="float")
        self.min_st_sum_in = TextInput(text="300", hint_text="Мин. сумма наклеек G", multiline=False, input_filter="float")
        self.min_st_cnt_in = TextInput(text="1", hint_text="Мин. наклеек (1-4)", multiline=False, input_filter="int")
        self.rarity_sp = Spinner(
            text="Все",
            values=("Все", "Rare", "Epic", "Legendary", "Arcane", "Nameless"),
            background_color=(0.18, 0.21, 0.28, 1)
        )
        filters.add_widget(self.max_price_in)
        filters.add_widget(self.min_st_sum_in)
        filters.add_widget(self.min_st_cnt_in)
        filters.add_widget(self.rarity_sp)
        self.feed_box.add_widget(filters)

        controls = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        self.start_btn = Button(text="СТАРТ", background_color=(0.06, 0.72, 0.5, 1), bold=True)
        self.stop_btn = Button(text="СТОП", background_color=(0.94, 0.27, 0.27, 1), bold=True)
        self.clear_btn = Button(text="Очистить", background_color=(0.96, 0.62, 0.04, 1), color=(0, 0, 0, 1), bold=True)

        self.start_btn.bind(on_press=lambda *_: self._set_running(True))
        self.stop_btn.bind(on_press=lambda *_: self._set_running(False))
        self.clear_btn.bind(on_press=lambda *_: self._clear_feed())

        controls.add_widget(self.start_btn)
        controls.add_widget(self.stop_btn)
        controls.add_widget(self.clear_btn)
        self.feed_box.add_widget(controls)

        scroll = ScrollView()
        self.lots_container = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        self.lots_container.bind(minimum_height=self.lots_container.setter("height"))
        scroll.add_widget(self.lots_container)
        self.feed_box.add_widget(scroll)

    def _build_db_screen(self):
        self.db_box = BoxLayout(orientation="vertical", spacing=dp(8))

        form = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        self.st_name_in = TextInput(hint_text="Название наклейки", multiline=False)
        self.st_price_in = TextInput(hint_text="Цена G", multiline=False, input_filter="float")
        save_btn = Button(text="+", size_hint_x=None, width=dp(50), background_color=(0.96, 0.62, 0.04, 1), color=(0, 0, 0, 1), bold=True)
        save_btn.bind(on_press=lambda *_: self._save_sticker())

        form.add_widget(self.st_name_in)
        form.add_widget(self.st_price_in)
        form.add_widget(save_btn)
        self.db_box.add_widget(form)

        scroll = ScrollView()
        self.db_container = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        self.db_container.bind(minimum_height=self.db_container.setter("height"))
        scroll.add_widget(self.db_container)
        self.db_box.add_widget(scroll)

    def show_screen(self, name: str):
        self.content.clear_widgets()
        if name == "feed":
            self.content.add_widget(self.feed_box)
            self.btn_feed.background_color = (0.23, 0.51, 0.96, 1)
            self.btn_db.background_color = (0.18, 0.21, 0.28, 1)
        else:
            self._refresh_db_list()
            self.content.add_widget(self.db_box)
            self.btn_db.background_color = (0.23, 0.51, 0.96, 1)
            self.btn_feed.background_color = (0.18, 0.21, 0.28, 1)

    def _refresh_db_list(self):
        self.db_container.clear_widgets()
        for st in self.db.get_all():
            lbl = Label(
                text=f"[b]{st.name}[/b] ({st.collection}) — [color=F59E0B]{st.price:.0f} G[/color]",
                markup=True, size_hint_y=None, height=dp(34), halign="left"
            )
            lbl.bind(size=lbl.setter("text_size"))
            self.db_container.add_widget(lbl)

    def _save_sticker(self):
        name = self.st_name_in.text.strip()
        try:
            price = float(self.st_price_in.text)
        except ValueError:
            return
        if name:
            self.db.upsert_sticker(name, "Custom", price)
            self.st_name_in.text = ""
            self.st_price_in.text = ""
            self._refresh_db_list()

    def _set_running(self, value: bool):
        self.running = value
        self._update_status()

    def _clear_feed(self):
        self.lots_container.clear_widgets()
        self.seen_hashes.clear()
        self.scanned = 0
        self.found = 0
        self._update_status()

    def _update_status(self):
        state = "[color=10B981]LIVE[/color]" if self.running else "[color=EF4444]СТОП[/color]"
        self.status_lbl.text = f"{state} | {self.found}/{self.scanned}"

    def _generate_lot(self) -> MarketLot:
        stickers = self.db.get_all()
        skin_name, rarity = random.choice(SAMPLE_SKINS)
        is_st = random.random() < 0.25
        count = random.choices([1, 2, 3, 4], weights=[25, 25, 20, 30])[0]

        base_map = {
            "Rare": random.uniform(2.0, 20.0),
            "Epic": random.uniform(15.0, 75.0),
            "Legendary": random.uniform(60.0, 220.0),
            "Arcane": random.uniform(180.0, 1100.0),
            "Nameless": random.uniform(2500.0, 8000.0),
        }
        base_price = base_map.get(rarity, 50.0) * (1.7 if is_st else 1.0)
        is_snipe = random.random() < 0.35
        chosen = []
        for _ in range(count):
            pool = [s for s in stickers if (s.price >= 250 if is_snipe else s.price <= 300)]
            chosen.append(random.choice(pool or stickers))

        price = round(
            base_price + (random.uniform(0.5, 15.0) if is_snipe else sum(s.price for s in chosen) * 0.55),
            2,
        )
        return MarketLot(skin_name=skin_name, rarity=rarity, price=price, stickers=chosen, is_stattrack=is_st)

    def _matches(self, lot: MarketLot) -> bool:
        try:
            max_p = float(self.max_price_in.text or "999999")
            min_sum = float(self.min_st_sum_in.text or "0")
            min_cnt = int(self.min_st_cnt_in.text or "1")
        except ValueError:
            return True

        if lot.price > max_p:
            return False
        if lot.total_sticker_value < min_sum:
            return False
        if lot.sticker_count < min_cnt:
            return False
        if self.rarity_sp.text != "Все" and lot.rarity != self.rarity_sp.text:
            return False
        return True

    def _worker_loop(self):
        while True:
            if self.running and self.db.get_all():
                for _ in range(random.randint(2, 4)):
                    if not self.running:
                        break
                    lot = self._generate_lot()
                    self.scanned += 1
                    if self._matches(lot) and lot.unique_hash not in self.seen_hashes:
                        self.seen_hashes.add(lot.unique_hash)
                        self.found += 1
                        Clock.schedule_once(lambda dt, l=lot: self._add_lot_widget(l), 0)
                Clock.schedule_once(lambda dt: self._update_status(), 0)
            time.sleep(2.5)

    def _add_lot_widget(self, lot: MarketLot):
        r_tag = RARITY_TEXT.get(lot.rarity, lot.rarity)
        st_tag = "StatTrack™ " if lot.is_stattrack else ""
        st_list = ", ".join(f"{s.name} ({s.price:.0f}G)" for s in lot.stickers)

        card = Label(
            text=(
                f"[b]{st_tag}{lot.skin_name}[/b] [{r_tag}] — [color=FBBF24]{lot.price:.0f} G[/color]
"
                f"Наклейки: [color=60A5FA]{lot.total_sticker_value:.0f} G[/color] (x{lot.value_multiplier}) | {lot.found_at}
"
                f"[size=12sp][color=D1D5DB]{st_list}[/color][/size]"
            ),
            markup=True,
            size_hint_y=None,
            height=dp(78),
            halign="left",
            valign="middle"
        )
        card.bind(size=card.setter("text_size"))
        self.lots_container.add_widget(card, index=len(self.lots_container.children))


if __name__ == "__main__":
    SO2TrackerApp().run()
