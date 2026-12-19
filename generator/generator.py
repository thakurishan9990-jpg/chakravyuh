import random
import math
import re
from collections import defaultdict
from datetime import datetime, timedelta
from faker import Faker

fake = Faker()
Faker.seed(42)
random.seed(42)


# Indian cities with approximate lat/lon - simulates the device/IP derived
# location a real PSP would attach to each transaction.
CITIES = {
    "Delhi":      (28.6139, 77.2090),
    "Mumbai":     (19.0760, 72.8777),
    "Bengaluru":  (12.9716, 77.5946),
    "Chennai":    (13.0827, 80.2707),
    "Kolkata":    (22.5726, 88.3639),
    "Hyderabad":  (17.3850, 78.4867),
    "Pune":       (18.5204, 73.8567),
    "Ahmedabad":  (23.0225, 72.5714),
    "Jaipur":     (26.9124, 75.7873),
    "Lucknow":    (26.8467, 80.9462),
    "Dehradun":   (30.3165, 78.0322),
    "Ghaziabad":  (28.6692, 77.4538),
}

CITY_NAMES = list(CITIES.keys())

# Merchant categories. Real networks use MCC codes; UPI PSPs carry similar
# merchant category data. Some categories carry far higher fraud risk.
CATEGORY_RISK = {
    "grocery":      0.0,
    "fuel":         0.0,
    "utilities":    0.0,
    "restaurant":   0.0,
    "retail":       0.0,
    "p2p":          0.0,
    "gaming":       0.6,
    "crypto":       0.9,
    "investment":   0.8,
    "forex":        0.7,
}

LOW_RISK_CATEGORIES = ["grocery", "fuel", "utilities", "restaurant", "retail", "p2p"]
HIGH_RISK_CATEGORIES = ["gaming", "crypto", "investment", "forex"]

# P2M (grocery/fuel/utilities/restaurant/retail) vs. P2P ("p2p") weighted to
# NPCI's reported 63/37 merchant-vs-peer transaction split. See CALIBRATION.md.
P2M_P2P_WEIGHTS = [0.126, 0.126, 0.126, 0.126, 0.126, 0.37]

# Amount bands (rupees) and their selection weights for everyday transactions.
# Weights are chosen so the blended mean lands on NPCI's published average
# UPI ticket size (~Rs 1,300). See CALIBRATION.md.
NORMAL_AMOUNT_BANDS = [(20, 500), (500, 5000), (5000, 20000)]
NORMAL_AMOUNT_WEIGHTS = [0.62, 0.37, 0.01]


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance between two lat/lon points, in km."""
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
         * math.sin(dlon / 2) ** 2)
    return 2 * R * math.asin(math.sqrt(a))


def jitter_coords(lat, lon, km=8):
    dlat = random.uniform(-km, km) / 111.0
    dlon = random.uniform(-km, km) / (111.0 * math.cos(math.radians(lat)) + 1e-9)
    return round(lat + dlat, 5), round(lon + dlon, 5)


def make_vpa(name: str) -> str:
    return f"{name.lower().replace(' ', '.')}@upi"


# Synthetic bank identifiers. Deliberately generic codes rather than real bank
# names: the data is synthetic and should not read as any real bank's records.
BANKS = ["BANK_A", "BANK_B", "BANK_C", "BANK_D", "BANK_E"]

# Ground-truth account roles, written onto every transaction as
# sender_role / receiver_role so labels travel with the data (streaming
# windows, stress tests) without needing a separate table.
ROLE_NORMAL = "normal"
ROLE_MULE = "mule"
ROLE_LEGIT_HUB = "legit_hub"
ROLE_PONZI = "ponzi_operator"
ROLE_CORPORATE = "corporate"
ROLE_CASH = "cash_sink"

# Terminal "account" for cash withdrawals. Money that reaches it has left the
# traceable banking system - the exit point of a mule chain.
CASH_SINK = "cash.withdrawal@atm"


class UserPool:
    """Fake UPI users. Each has a home city - normal people mostly transact
    from near home - and a bank."""

    def __init__(self, initial_size=200):
        self.users = []
        self.home_city = {}
        self.active_trip = {}
        # Bank and role registries. Banks are drawn from a dedicated RNG so
        # adding them does not shift the global random sequence that the
        # existing Ponzi generator and stress tests depend on.
        self._bank_rng = random.Random(7)
        self.bank = {}
        self.role = {}
        self.group = {}      # chain_id / hub id / scheme id, for ground truth
        self.contacts = {}   # stable P2P contact lists (mule mode only)
        for _ in range(initial_size):
            self._add_user()

    def bank_of(self, vpa):
        if vpa == CASH_SINK:
            return None
        if vpa not in self.bank:
            self.bank[vpa] = self._bank_rng.choice(BANKS)
        return self.bank[vpa]

    def role_of(self, vpa):
        if vpa == CASH_SINK:
            return ROLE_CASH
        return self.role.get(vpa, ROLE_NORMAL)

    def contacts_of(self, vpa, rng=random):
        """A person's stable set of P2P contacts. Real people pay the same
        handful of friends and family, not uniformly random strangers."""
        c = self.contacts.get(vpa)
        if c is None:
            # Mules are real people's (rented) accounts, so they appear in
            # contact lists too - that is their cover traffic.
            peers = [u for u in self.users if u != vpa
                     and self.role_of(u) in (ROLE_NORMAL, ROLE_MULE)]
            c = rng.sample(peers, k=min(len(peers), rng.randint(5, 12)))
            self.contacts[vpa] = c
        return c

    def _add_user(self, vpa=None):
        vpa = vpa or make_vpa(fake.user_name())
        self.users.append(vpa)
        self.home_city[vpa] = random.choice(CITY_NAMES)
        return vpa

    def random_user(self):
        return random.choice(self.users)

    def new_user(self):
        return self._add_user(make_vpa(fake.user_name() + str(random.randint(1000, 9999))))

    def location_for(self, vpa, day=0, trip_prob=0.03):
        """Realistic location behaviour.

        Real people do not teleport between cities transaction by transaction.
        They are at home almost always, and occasionally take a TRIP - moving
        to another city and staying there for several days before returning.
        Modelling it per-transaction would manufacture fake "impossible
        travel" for ordinary users and drown the detector in false positives.
        """
        home = self.home_city.get(vpa, random.choice(CITY_NAMES))

        # Businesses and treasuries do not travel, and their location is a
        # fixed premises, not a phone moving around a city
        if self.role.get(vpa) in (ROLE_LEGIT_HUB, ROLE_CORPORATE):
            lat, lon = CITIES[home]
            return home, lat, lon

        trip = self.active_trip.get(vpa)
        if trip is not None:
            trip_city, start_day, length = trip
            if start_day <= day < start_day + length:
                city = trip_city
            else:
                del self.active_trip[vpa]
                city = home
        else:
            if random.random() < trip_prob:
                trip_city = random.choice([c for c in CITY_NAMES if c != home])
                length = random.randint(2, 6)
                self.active_trip[vpa] = (trip_city, day, length)
                city = trip_city
            else:
                city = home

        lat, lon = CITIES[city]
        lat, lon = jitter_coords(lat, lon)
        return city, lat, lon


def generate_normal_transaction(pool: UserPool, base_time: datetime, day: int = 0) -> dict:
    """Everyday UPI transaction. Noisy amounts, human timing, mostly low-risk
    categories, near home."""
    sender = pool.random_user()
    receiver = pool.random_user()
    while receiver == sender:
        receiver = pool.random_user()

    band = random.choices(NORMAL_AMOUNT_BANDS, weights=NORMAL_AMOUNT_WEIGHTS)[0]
    amount = round(random.uniform(*band), 2)

    # Normal users occasionally use gaming/crypto too, so it isn't a
    # trivial giveaway for the model.
    if random.random() < 0.05:
        category = random.choice(HIGH_RISK_CATEGORIES)
    else:
        category = random.choices(LOW_RISK_CATEGORIES, weights=P2M_P2P_WEIGHTS)[0]

    city, lat, lon = pool.location_for(sender, day=day)

    jitter = timedelta(
        hours=random.uniform(0, 23),
        minutes=random.uniform(0, 59),
        seconds=random.uniform(0, 59),
    )

    return {
        "sender": sender,
        "receiver": receiver,
        "amount": amount,
        "type": random.choice(["deposit", "payout"]),
        "timestamp": (base_time + jitter).isoformat(),
        "is_scam": False,
        "scheme_id": None,
        "category": category,
        "city": city,
        "lat": lat,
        "lon": lon,
    }


class ScamScheme:
    """Ponzi/HYIP ring: receives deposits from a growing pool of new senders,
    pays back a near-fixed percentage on a near-fixed schedule, routed through
    high-risk categories, operated from scattered locations (mule network)."""

    def __init__(self, scheme_id: str, pool: UserPool, payout_ratio=None, day_offset=0):
        self.scheme_id = scheme_id
        self.pool = pool
        self.scheme_account = make_vpa(f"scheme-{scheme_id}")
        self.payout_ratio = payout_ratio or random.uniform(0.05, 0.10)
        self.members = []
        self.day_offset = day_offset
        self.category = random.choice(["crypto", "investment", "gaming"])

    def _scattered_location(self):
        """Operator appears from a different city almost every time - this is
        the impossible-travel signal."""
        city = random.choice(CITY_NAMES)
        lat, lon = CITIES[city]
        lat, lon = jitter_coords(lat, lon)
        return city, lat, lon

    def onboard_new_members(self, day: int, base_time: datetime, count=None):
        count = count or max(1, int(2 + day * 1.5))
        txs = []
        for _ in range(count):
            victim = self.pool.new_user()
            # Range calibrated so the average net loss (deposit x (1 - payout_ratio))
            # matches the Finance Ministry's reported ~Rs 7,566 average UPI fraud
            # loss per incident. See CALIBRATION.md.
            deposit_amount = round(random.uniform(3000, 13000), 2)
            jitter = timedelta(hours=random.uniform(9, 21), minutes=random.uniform(0, 59))
            ts = base_time + timedelta(days=day) + jitter
            self.members.append((victim, deposit_amount, day))
            v_city, v_lat, v_lon = self.pool.location_for(victim, day=day)
            txs.append({
                "sender": victim,
                "receiver": self.scheme_account,
                "amount": deposit_amount,
                "type": "deposit",
                "timestamp": ts.isoformat(),
                "is_scam": True,
                "scheme_id": self.scheme_id,
                "category": self.category,
                "city": v_city,
                "lat": v_lat,
                "lon": v_lon,
            })
        return txs

    def daily_payouts(self, day: int, base_time: datetime):
        txs = []
        payout_hour = 10 + (hash(self.scheme_id) % 3)
        for victim, deposit_amount, deposit_day in self.members:
            if deposit_day >= day:
                continue
            payout_amount = round(deposit_amount * self.payout_ratio, 2)
            jitter = timedelta(minutes=random.uniform(-5, 5))
            ts = base_time + timedelta(days=day) + timedelta(hours=payout_hour) + jitter
            city, lat, lon = self._scattered_location()
            txs.append({
                "sender": self.scheme_account,
                "receiver": victim,
                "amount": payout_amount,
                "type": "payout",
                "timestamp": ts.isoformat(),
                "is_scam": True,
                "scheme_id": self.scheme_id,
                "category": self.category,
                "city": city,
                "lat": lat,
                "lon": lon,
            })
        return txs


def annotate(txns, pool):
    """Stamp bank and ground-truth role/group onto every transaction.

    Banks and roles are per ACCOUNT; they are denormalised onto each row as
    sender_* / receiver_* so labels travel with any slice of the stream.
    """
    for t in txns:
        t.setdefault("chain_id", None)
        t.setdefault("scheme_id", None)
        sb = pool.bank_of(t["sender"])
        rb = pool.bank_of(t["receiver"])
        t["sender_bank"] = sb
        # A cash withdrawal happens at the account's own bank
        t["receiver_bank"] = rb if rb is not None else sb
        t["sender_role"] = pool.role_of(t["sender"])
        t["receiver_role"] = pool.role_of(t["receiver"])
        t["sender_group"] = pool.group.get(t["sender"])
        t["receiver_group"] = pool.group.get(t["receiver"])
    return txns


def generate_dataset(num_days=14, normal_txns_per_day=400, num_schemes=3,
                     mode="ponzi", **mule_kwargs):
    """mode="ponzi" - the original V1 dataset (normal traffic + Ponzi rings).
    mode="mule"  - FIN06 multi-bank dataset (see generate_mule_dataset).
    mode="both"  - mule dataset with Ponzi rings layered on top.
    """
    if mode in ("mule", "both"):
        return generate_mule_dataset(
            num_days=num_days, normal_txns_per_day=normal_txns_per_day,
            num_schemes=num_schemes if mode == "both" else 0, **mule_kwargs)

    # Default of 400/day for a 300-user pool approximates NPCI's reported
    # ~1.33 transactions/user/day (national daily volume / active users).
    # See CALIBRATION.md.
    pool = UserPool(initial_size=300)
    base_time = datetime(2026, 8, 1)
    all_txns = []

    schemes = [ScamScheme(f"S{i+1}", pool, day_offset=i) for i in range(num_schemes)]
    for s in schemes:
        pool.role[s.scheme_account] = ROLE_PONZI
        pool.group[s.scheme_account] = s.scheme_id

    for day in range(num_days):
        day_time = base_time + timedelta(days=day)

        for _ in range(normal_txns_per_day):
            all_txns.append(generate_normal_transaction(pool, day_time, day=day))

        for scheme in schemes:
            if day >= scheme.day_offset:
                all_txns.extend(scheme.onboard_new_members(day - scheme.day_offset, base_time))
                all_txns.extend(scheme.daily_payouts(day - scheme.day_offset, base_time))

    annotate(all_txns, pool)
    all_txns.sort(key=lambda t: t["timestamp"])
    return all_txns


# ===========================================================================
# FIN06: cross-bank mule network dataset
# ===========================================================================
#
# Three kinds of account matter here:
#
#   LEGIT HUBS   merchants and billers. High fan-in from many unrelated
#                customers, LOW fan-out (periodic settlement to the owner and
#                the odd supplier payment). Money accumulates. Payroll
#                accounts are also legit hubs: one funding credit, then a
#                same-day salary run - a legitimate pass-through that happens
#                once, not repeatedly.
#
#   MULE CHAINS  3-6 layers of mule accounts. Victims pay the entry mule;
#                each layer forwards within minutes-hours keeping a 1-4% cut,
#                so its balance falls back to near zero; the last layer
#                withdraws cash. Layers may split (fan-out) and re-merge
#                (fan-in). Most chains hop across banks; some stay in one.
#
#   EVERYONE ELSE ordinary people: a salary credit, then spending at
#                merchants, P2P with a stable set of contacts, occasional
#                cash withdrawals.
#
# Ground truth: role == "mule" for every chain account (entry, middle, exit).
# Victims are ordinary people and are NOT labelled mules.

HUB_CATEGORIES = ["grocery", "fuel", "restaurant", "retail", "utilities"]


_used_company_vpas = set()


def _company_vpa(tag):
    """Business VPA. `tag` is NOT embedded - account names must never leak
    ground truth to the detector or to anyone looking at the graph."""
    while True:
        name = re.sub(r"[^a-z0-9]+", ".", fake.company().lower()).strip(".")
        vpa = f"{name}{random.randint(10, 99)}@upi"
        if vpa not in _used_company_vpas:
            _used_company_vpas.add(vpa)
            return vpa


def register_account(pool, vpa, role, group=None, city=None, bank=None):
    """Register a non-person account (hub, treasury) without adding it to
    the random-counterparty pool."""
    pool.role[vpa] = role
    if group:
        pool.group[vpa] = group
    pool.home_city[vpa] = city or random.choice(CITY_NAMES)
    if bank:
        pool.bank[vpa] = bank
    return vpa


def _tx(pool, sender, receiver, amount, ts, day, type_="transfer",
        category="p2p", is_scam=False, chain_id=None, scheme_id=None):
    city, lat, lon = pool.location_for(sender, day=day)
    return {
        "sender": sender,
        "receiver": receiver,
        "amount": round(float(amount), 2),
        "type": type_,
        "timestamp": ts.isoformat(),
        "is_scam": is_scam,
        "scheme_id": scheme_id,
        "chain_id": chain_id,
        "category": category,
        "city": city,
        "lat": lat,
        "lon": lon,
    }


class LegitHub:
    """Merchant / biller: many customers pay in, money mostly stays.

    Outflows are a settlement to the owner every few days (40-70% of the
    balance) and an occasional supplier payment on a different day.
    """

    def __init__(self, hub_id, pool, kind="merchant"):
        self.hub_id = hub_id
        self.kind = kind
        self.pool = pool
        self.category = random.choice(HUB_CATEGORIES)
        self.account = register_account(pool, _company_vpa(hub_id),
                                        ROLE_LEGIT_HUB, hub_id)
        normals = [u for u in pool.users if pool.role_of(u) == ROLE_NORMAL]
        self.owner = random.choice(normals)
        self.suppliers = [register_account(pool, _company_vpa(f"{hub_id}sup{i}"),
                                           ROLE_CORPORATE, hub_id)
                          for i in range(random.randint(1, 3))]
        self.settle_every = random.randint(3, 7)
        self.popularity = random.uniform(0.5, 2.0)
        self.balance = 0.0

    def receive(self, amount):
        self.balance += amount

    def daily_outflows(self, day, base_time):
        txns = []
        day_start = base_time + timedelta(days=day)
        if day > 0 and day % self.settle_every == 0 and self.balance > 0:
            amt = self.balance * random.uniform(0.4, 0.7)
            ts = day_start + timedelta(hours=random.uniform(19, 22))
            txns.append(_tx(self.pool, self.account, self.owner, amt, ts, day,
                            category=self.category))
            self.balance -= amt
        elif day > 0 and random.random() < 0.2 and self.balance > 0:
            amt = self.balance * random.uniform(0.05, 0.15)
            ts = day_start + timedelta(hours=random.uniform(11, 16))
            txns.append(_tx(self.pool, self.account, random.choice(self.suppliers),
                            amt, ts, day, category=self.category))
            self.balance -= amt
        return txns


class Payroll:
    """Payroll account: one funding credit from the company treasury, then a
    salary to every employee the same morning. A legitimate high-fan-out
    pass-through - but a single event, not a repeating pattern."""

    def __init__(self, hub_id, pool, employees, pay_day):
        self.hub_id = hub_id
        self.pool = pool
        bank = random.choice(BANKS)
        self.account = register_account(pool, _company_vpa(hub_id),
                                        ROLE_LEGIT_HUB, hub_id, bank=bank)
        self.treasury = register_account(pool, _company_vpa(f"{hub_id}trs"),
                                         ROLE_CORPORATE, hub_id, bank=bank)
        self.employees = employees
        self.pay_day = pay_day

    def salary_for(self, vpa):
        # Recruited mules skew to students / low-income - smaller salaries
        if self.pool.role_of(vpa) == ROLE_MULE:
            return random.uniform(8000, 25000)
        return random.uniform(15000, 120000)

    def run(self, base_time):
        day = self.pay_day
        day_start = base_time + timedelta(days=day)
        salaries = [(e, self.salary_for(e)) for e in self.employees]
        total = sum(a for _, a in salaries)
        fund_ts = day_start + timedelta(hours=8, minutes=random.uniform(0, 40))
        txns = [_tx(self.pool, self.treasury, self.account, total * 1.01,
                    fund_ts, day)]
        for e, amt in salaries:
            ts = day_start + timedelta(hours=random.uniform(9.5, 12))
            txns.append(_tx(self.pool, self.account, e, amt, ts, day))
        return txns


class MuleChain:
    """A layering chain: victims -> entry mule -> ... -> exit mule -> cash.

    depth       number of mule layers (3-6)
    cross_bank  if True, layers hop between banks; else the whole chain sits
                inside one bank (still a mule chain - just not cross-bank)
    """

    def __init__(self, chain_id, pool, depth, cross_bank, num_days):
        self.chain_id = chain_id
        self.pool = pool
        self.depth = depth
        self.cross_bank = cross_bank
        self.layers = []
        bank = random.choice(BANKS)
        for i in range(depth):
            width = 1 if i in (0, depth - 1) else random.choices([1, 2, 3], [0.35, 0.45, 0.2])[0]
            layer = []
            for _ in range(width):
                if cross_bank and i > 0 and random.random() < 0.7:
                    bank = random.choice([b for b in BANKS if b != bank])
                acct = pool.new_user()
                pool.role[acct] = ROLE_MULE
                pool.group[acct] = chain_id
                pool.bank[acct] = bank
                layer.append(acct)
            self.layers.append(layer)
        if cross_bank:
            # Guarantee at least one bank boundary
            banks = {pool.bank[a] for layer in self.layers for a in layer}
            if len(banks) == 1:
                last = self.layers[-1][0]
                pool.bank[last] = random.choice([b for b in BANKS if b != pool.bank[last]])
        n_runs = random.randint(3, 5)
        self.run_days = sorted(random.sample(range(max(num_days - 1, n_runs)), n_runs))

    @property
    def accounts(self):
        return [a for layer in self.layers for a in layer]

    def _t(self, s, r, amt, ts, day, type_="transfer"):
        return _tx(self.pool, s, r, amt, ts, day, type_=type_, category="p2p",
                   is_scam=True, chain_id=self.chain_id)

    def run(self, day, base_time):
        txns = []
        entry = self.layers[0][0]
        start = base_time + timedelta(days=day, hours=random.uniform(8, 18))
        victims = random.sample(
            [u for u in self.pool.users if self.pool.role_of(u) == ROLE_NORMAL],
            random.randint(2, 6))

        total, last = 0.0, start
        for v in victims:
            ts = start + timedelta(minutes=random.uniform(0, 150))
            amt = round(random.uniform(5000, 60000), 2)
            txns.append(self._t(v, entry, amt, ts, day))
            total += amt
            last = max(last, ts)

        bal, ready = {entry: total}, {entry: last}
        for i in range(len(self.layers) - 1):
            nxt = self.layers[i + 1]
            new_bal, new_ready = defaultdict(float), {}
            for acct in self.layers[i]:
                amt = bal.get(acct, 0.0)
                if amt <= 0:
                    continue
                fwd = amt * (1 - random.uniform(0.01, 0.04))   # mule keeps a cut
                # Split across every account in the next layer
                raw = [random.uniform(0.5, 1.5) for _ in nxt]
                shares = [r / sum(raw) for r in raw]
                for tgt, sh in zip(nxt, shares):
                    ts = ready[acct] + timedelta(minutes=random.uniform(5, 180))
                    a = round(fwd * sh, 2)
                    txns.append(self._t(acct, tgt, a, ts, day))
                    new_bal[tgt] += a
                    new_ready[tgt] = max(new_ready.get(tgt, ts), ts)
            bal, ready = new_bal, new_ready

        # Exit layer withdraws cash in ATM-sized pieces
        for acct, amt in bal.items():
            remaining = amt * (1 - random.uniform(0.01, 0.03))
            n = min(6, max(1, math.ceil(remaining / 40000)))
            ts = ready[acct]
            for _ in range(n):
                ts = ts + timedelta(minutes=random.uniform(10, 90))
                txns.append(self._t(acct, CASH_SINK, remaining / n, ts, day,
                                    type_="withdrawal"))
        return txns


def generate_normal_transaction_mm(pool, hubs, base_time, day=0):
    """Everyday transaction in the multi-bank world: P2M at a merchant hub,
    P2P with a stable contact, or a small cash withdrawal."""
    sender = pool.random_user()
    band = random.choices(NORMAL_AMOUNT_BANDS, weights=NORMAL_AMOUNT_WEIGHTS)[0]
    amount = round(random.uniform(*band), 2)
    ts = base_time + timedelta(hours=random.uniform(0, 23.9))
    r = random.random()

    if r < 0.04:
        return _tx(pool, sender, CASH_SINK, random.uniform(500, 10000), ts, day,
                   type_="withdrawal", category="p2p"), None
    if r < 0.04 + 0.55 and hubs:
        hub = random.choices(hubs, weights=[h.popularity for h in hubs])[0]
        hub.receive(amount)
        return _tx(pool, sender, hub.account, amount, ts, day,
                   type_=random.choice(["deposit", "payout"]),
                   category=hub.category), hub

    receiver = random.choice(pool.contacts_of(sender))
    category = (random.choice(HIGH_RISK_CATEGORIES) if random.random() < 0.05
                else "p2p")
    return _tx(pool, sender, receiver, amount, ts, day,
               type_=random.choice(["deposit", "payout"]),
               category=category), None


def generate_mule_dataset(num_days=14, normal_txns_per_day=400, num_chains=6,
                          num_merchants=10, num_payroll=2, cross_bank_share=0.67,
                          num_schemes=0, seed=42):
    """FIN06 multi-bank dataset with planted mule chains and legit hubs.

    Deterministic for a given seed so demos and metrics are reproducible.
    """
    random.seed(seed)
    Faker.seed(seed)
    _used_company_vpas.clear()
    pool = UserPool(initial_size=300)
    base_time = datetime(2026, 8, 1)
    txns = []

    n_cross = round(num_chains * cross_bank_share)
    chains = [MuleChain(f"M{i+1}", pool, depth=random.randint(3, 6),
                        cross_bank=i < n_cross, num_days=num_days)
              for i in range(num_chains)]
    hubs = [LegitHub(f"HUB-MER-{i+1}", pool) for i in range(num_merchants)]

    people = list(pool.users)
    payrolls = []
    for i in range(num_payroll):
        employees = people[i::num_payroll]
        payrolls.append(Payroll(f"HUB-PAY-{i+1}", pool, employees,
                                pay_day=i % max(1, num_days)))

    schemes = [ScamScheme(f"S{i+1}", pool, day_offset=i) for i in range(num_schemes)]
    for s in schemes:
        pool.role[s.scheme_account] = ROLE_PONZI
        pool.group[s.scheme_account] = s.scheme_id

    for p in payrolls:
        txns.extend(p.run(base_time))

    for day in range(num_days):
        day_time = base_time + timedelta(days=day)
        for _ in range(normal_txns_per_day):
            tx, _hub = generate_normal_transaction_mm(pool, hubs, day_time, day=day)
            txns.append(tx)
        for hub in hubs:
            txns.extend(hub.daily_outflows(day, base_time))
        for chain in chains:
            if day in chain.run_days:
                txns.extend(chain.run(day, base_time))
        for scheme in schemes:
            if day >= scheme.day_offset:
                txns.extend(scheme.onboard_new_members(day - scheme.day_offset, base_time))
                txns.extend(scheme.daily_payouts(day - scheme.day_offset, base_time))

    annotate(txns, pool)
    txns.sort(key=lambda t: t["timestamp"])
    return txns


def ground_truth_summary(txns):
    """Per-account labels recovered from a transaction list."""
    roles, groups, banks = {}, {}, {}
    for t in txns:
        for side in ("sender", "receiver"):
            a = t[side]
            roles.setdefault(a, t.get(f"{side}_role"))
            groups.setdefault(a, t.get(f"{side}_group"))
            banks.setdefault(a, t.get(f"{side}_bank"))
    chains = defaultdict(list)
    for a, r in roles.items():
        if r == ROLE_MULE:
            chains[groups[a]].append(a)
    return {
        "accounts": len(roles) - (1 if CASH_SINK in roles else 0),
        "mule_accounts": sum(1 for r in roles.values() if r == ROLE_MULE),
        "legit_hubs": sum(1 for r in roles.values() if r == ROLE_LEGIT_HUB),
        "ponzi_operators": sum(1 for r in roles.values() if r == ROLE_PONZI),
        "chains": {c: {"accounts": len(a),
                       "banks": sorted({banks[x] for x in a})}
                   for c, a in sorted(chains.items())},
    }


if __name__ == "__main__":
    import json
    data = generate_dataset(mode="mule")
    scam_count = sum(1 for t in data if t["is_scam"])
    print(f"Generated {len(data)} transactions, {scam_count} mule-chain "
          f"({scam_count/len(data)*100:.1f}%)")
    print(json.dumps(ground_truth_summary(data), indent=2))
    print(f"Sample: {data[0]}")
