# Cardápio Digital & Kitchen Display System (KDS)

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.0+-000000?style=for-the-badge&logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Relational_DB-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![Bootstrap](https://img.shields.io/badge/Bootstrap-5-7952B3?style=for-the-badge&logo=bootstrap&logoColor=white)
![JavaScript](https://img.shields.io/badge/Vanilla_JS-ES6+-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)

#### Video Demo: <https://www.youtube.com/watch?v=hgAXJ95meFM>

---

## The Problem & The Solution

In busy small restaurants, cafés, and snack bars, paper order slips get lost, handwriting causes kitchen mistakes, and customers are left wondering whether their food has even started being prepared.

**Cardápio Digital** solves this friction with a **local-first, lightweight web platform** that bridges the dining room and the kitchen in real time:

1. **Customers** scan/open the menu on their device, customize an interactive cart with table numbers and preparation notes, and watch their order status change live without refreshing the browser.
2. **Kitchen Staff** receive incoming tickets automatically in arrival order (FIFO), advance preparation stages with one click, and track daily revenue.
3. **Managers** control the entire menu catalog safely—adding, editing, pausing, or deleting items without ever corrupting historical sales data.

---

## Real-Time Order Lifecycle

```mermaid
flowchart LR
    A[📱 Customer Menu] -->|POST /fazer-pedido| B[(SQLite DB)]
    B -->|5s Polling| C[👨‍🍳 Kitchen Dashboard]
    C -->|Status Update| B
    B -->|10s Polling| D[⏱️ Live Customer Tracker]
    C -->|Delivered / Canceled| E[📊 History & Revenue]
```

---

## Key Capabilities

| Experience | Highlights |
| :--- | :--- |
| **Customer Flow** | Category-grouped menu formatted in Brazilian Real (`R$`), interactive cart with live subtotals, automatic status tracking (`10s` polling that auto-stops upon completion), and a session-isolated **"Meus Pedidos"** history. |
| **Kitchen Display** | Live ticket queue (`5s` polling) ordered by arrival, one-click status progression (`Pendente` → `Em preparo` → `Pronto` → `Entregue`), protected order cancellation with confirmation prompts, and XSS-safe dynamic rendering. |
| **Operations & Revenue** | Filterable order history (`Todos`, `Entregues`, `Cancelados`) with live summary cards calculating net revenue exclusively from delivered orders. |
| **Menu Administration** | Full product CRUD with category autocomplete (`<datalist>`), mandatory descriptions, instant availability toggling (`Pausar` / `Ativar`), and conditional deletion protection. |

---

## Project Architecture

```text
Cardapio_Digital/
├── app.py                        # Flask server, security layer, Jinja filters & REST/HTML routes
├── schema.sql                    # Relational SQLite schema (4 tables) + initial seed data
├── requirements.txt              # Project dependencies (Flask & Werkzeug)
├── static/
│   └── js/
│       ├── carrinho.js           # Client-side cart state, 409 conflict sync & async order submission
│       ├── cozinha.js            # 5s kitchen polling, event delegation & 401 session guard
│       └── pedido_status.js      # 10s customer status polling with automatic termination
└── templates/
    ├── layout.html               # Base Bootstrap 5 layout with dynamic role-based navbar
    ├── cardapio.html             # Customer storefront & interactive cart sidebar
    ├── pedido_status.html        # Live order tracker for a single ticket
    ├── meus_pedidos.html         # Customer's session-scoped order history
    ├── login.html                # Staff authentication view
    ├── cozinha.html              # Active kitchen queue cards
    ├── cozinha_historico.html    # Delivered/canceled orders & revenue metrics
    ├── admin_produtos.html       # Product creation form & catalog management table
    └── admin_produto_editar.html # Product editing & conditional deletion screen
```

### Database Schema (`schema.sql`)

* **`usuarios`**: Stores staff credentials using salted password hashes (`werkzeug.security`).
* **`produtos`**: Stores menu items, prices, descriptions, categories, and a boolean `disponivel` flag.
* **`pedidos`**: Tracks table number, preparation notes, lifecycle `status`, total amount, and UTC timestamps.
* **`itens_pedido`**: Junction table linking orders to products while snapshotting `preco_unitario` at purchase time.

---

## Engineering & Design Decisions

### 1. Zero-Trust Cart, Checkout Validation & Price Snapshotting
Never trust client-side financial data for billing. When a customer submits an order, `carrinho.js` sends `produto_id`, `quantidade`, and a snapshot of the item details displayed on screen (`nome_esperado`, `preco_esperado`, `descricao_esperada`). The Flask back-end (`POST /fazer-pedido`) validates every item against live SQLite records and calculates totals exclusively on the server. If any item was paused, deleted, or edited (name, description, or price) while sitting in the cart, the server blocks the order with HTTP `409 Conflict` and returns the affected items—allowing `carrinho.js` to remove unavailable products, update modified cards and cart totals automatically, and ask the customer to review before resubmitting. Finally, `itens_pedido` snapshots `preco_unitario` at checkout so future price changes do not alter past receipts or revenue reports.

### 2. Soft-Pause vs. Conditional Hard-Delete
Deleting a product that has already been sold would break foreign-key integrity and erase items from historical orders. To solve this cleanly:
* Items **with zero prior sales** can be permanently deleted (`DELETE`) from the edit screen—ideal for fixing typos or duplicate entries.
* Items **linked to existing orders** are protected against deletion; staff are guided to use **Pausar** (`disponivel = 0`), which immediately hides the item from customers while keeping financial history intact.

### 3. Multi-Layered Security & Session Isolation
* **Staff Protection**: Routes under `/cozinha`, `/admin`, and `/api/pedidos` are guarded by a custom `@login_required` decorator that validates both session cookies and database user existence, returning `401 Unauthorized` JSON responses for API calls.
* **Anti-Cache Headers**: An `@app.after_request` hook injects `Cache-Control: no-store` on restricted routes so browser back-navigation cannot expose kitchen or admin screens after logout.
* **Customer Privacy**: Placed order IDs are stored in `session["meus_pedidos"]`. Attempting to access `/pedido/<id>` or `/api/pedido/<id>/status` for an order belonging to another table is blocked, preventing sequential ID enumeration.
* **Cookie Hardening**: Session cookies enforce `HttpOnly`, `SameSite=Lax`, and an 8-hour expiration window.

### 4. Lightweight HTTP Polling over WebSockets
Instead of introducing heavy asynchronous servers or message brokers, real-time synchronization is achieved via targeted Fetch API polling (`5s` for the kitchen, `10s` for customers). Customer polling automatically clears its interval once an order reaches `Entregue` or `Cancelado`, keeping server load minimal and deployment effortless on any local machine.

### 5. Localized UX Filters
Custom Jinja filters (`brl` and `data_br`) handle currency formatting (`R$ 1.250,50`) and convert SQLite's default UTC timestamps into local Brazilian time (`UTC-3`), keeping templates clean and readable.

---

## Quickstart

1. **Clone the repository and navigate into the folder:**
   ```bash
   git clone https://github.com/EduAlves7/Cardapio_Digital.git
   cd Cardapio_Digital
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS / Linux:
   source .venv/bin/activate
   ```

3. **Install dependencies and run the server:**
   ```bash
   pip install -r requirements.txt
   python app.py
   ```
   > On the first run, `app.py` automatically creates `cardapio.db` from `schema.sql`, populates sample dishes, and creates the default staff account (`admin` / `admin123`).

4. **Open in your browser:**
   - **Customer Menu:** `http://127.0.0.1:5000`
   - **Staff Login:** `http://127.0.0.1:5000/login` *(use a private/incognito window to simulate a customer simultaneously on the same computer)*