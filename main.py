import asyncio
import json
import random
import sqlite3
import secrets
import os
import sys
from datetime import datetime
from typing import Tuple

from aiogram import Bot, Dispatcher, types
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiohttp import web

# ============= CONFIG =============
BOT_TOKEN = os.environ.get("8774486124:AAFieSvZPjUN9ODAWJ8-LcdfvKpn6z29kbA", "YOUR_BOT_TOKEN_HERE")
BOT_USERNAME = os.environ.get("@Bldgames_bot", "YOUR_BOT_USERNAME")
PORT = int(os.environ.get("PORT", 8080))

# ============= DATABASE =============
def init_db():
    conn = sqlite3.connect('game_bot.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY,
                  username TEXT,
                  balance INTEGER DEFAULT 1000,
                  level INTEGER DEFAULT 1,
                  xp INTEGER DEFAULT 0,
                  games_played INTEGER DEFAULT 0,
                  wins INTEGER DEFAULT 0,
                  total_bet INTEGER DEFAULT 0,
                  max_win REAL DEFAULT 0,
                  referral_code TEXT,
                  referrer_id INTEGER)''')
    c.execute('''CREATE TABLE IF NOT EXISTS referral_earnings
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER,
                  earned INTEGER)''')
    c.execute('''CREATE TABLE IF NOT EXISTS bets
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER,
                  game_type TEXT,
                  bet_amount INTEGER,
                  multiplier REAL,
                  win_amount INTEGER,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect('game_bot.db')
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = c.fetchone()
    if not user:
        code = secrets.token_hex(4).upper()
        c.execute("INSERT INTO users (user_id, referral_code, balance) VALUES (?, ?, ?)", (user_id, code, 1000))
        conn.commit()
        c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        user = c.fetchone()
    conn.close()
    return user

def update_balance(user_id, amount):
    conn = sqlite3.connect('game_bot.db')
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

# ============= GAMES =============
class Games:
    @staticmethod
    def plinko(risk, rows):
        # возвращает множитель
        multipliers = {
            'low': [0.5, 0.8, 1.0, 1.2, 1.5, 1.2, 1.0, 0.8, 0.5],
            'medium': [0.2, 0.5, 1.0, 2.0, 3.0, 2.0, 1.0, 0.5, 0.2],
            'high': [0.1, 0.2, 0.5, 1.0, 5.0, 10.0, 5.0, 1.0, 0.5, 0.2, 0.1]
        }
        pos = random.randint(0, len(multipliers[risk]) - 1)
        return multipliers[risk][pos]
    
    @staticmethod
    def dice():
        return random.randint(1, 6)
    
    @staticmethod
    def rocket_crash():
        return round(1.01 + (random.random() ** 1.5) * 9, 2)
    
    @staticmethod
    def mines_board(mine_count):
        total = 25
        mines = random.sample(range(total), mine_count)
        return mines

# ============= WEBAPP HTML =============
HTML = """
<!DOCTYPE html>
<html>
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <script src="https://telegram.org/js/telegram-web-app.js"></script>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            background: linear-gradient(135deg, #0a0a0a 0%, #1a0000 100%);
            color: white;
            font-family: system-ui;
            padding-bottom: 70px;
        }
        .container { padding: 15px; max-width: 500px; margin: 0 auto; }
        .card {
            background: rgba(20,20,20,0.9);
            border-radius: 20px;
            padding: 15px;
            margin-bottom: 15px;
            border: 1px solid #ff3333;
        }
        .game-card {
            background: #1a1a1a;
            border-radius: 16px;
            padding: 15px;
            margin-bottom: 12px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-left: 4px solid #ff3333;
        }
        .balance {
            font-size: 28px;
            color: #ffcc00;
            text-align: center;
            margin: 10px 0;
        }
        .nav {
            position: fixed;
            bottom: 0;
            left: 0;
            right: 0;
            background: #000;
            display: flex;
            justify-content: space-around;
            padding: 10px 0 20px;
            border-top: 1px solid #ff3333;
        }
        .nav-item {
            text-align: center;
            color: #888;
            cursor: pointer;
        }
        .nav-item.active { color: #ff3333; }
        button {
            background: #ff3333;
            border: none;
            padding: 10px 20px;
            border-radius: 30px;
            color: white;
            font-weight: bold;
            cursor: pointer;
        }
        input {
            background: #222;
            border: 1px solid #ff3333;
            padding: 10px;
            border-radius: 12px;
            color: white;
            width: 100%;
            margin: 10px 0;
        }
        .hidden { display: none; }
        .leaderboard-item {
            display: flex;
            justify-content: space-between;
            padding: 10px;
            border-bottom: 1px solid #333;
        }
        .mines-grid {
            display: grid;
            grid-template-columns: repeat(5, 1fr);
            gap: 8px;
            margin: 20px 0;
        }
        .mine-cell {
            aspect-ratio: 1;
            background: #ff3333;
            border-radius: 12px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 20px;
            cursor: pointer;
        }
        .multiplier {
            font-size: 32px;
            color: #ffcc00;
            text-align: center;
        }
    </style>
</head>
<body>
<div id="app">
    <div class="container">
        <div class="card" style="text-align:center">
            <div>⭐ <span id="balance">0</span></div>
            <div id="level"></div>
        </div>
        
        <div id="home-view">
            <div class="game-card" onclick="gamePlinko()">
                <div><b>Plinko</b><br><small>x2 x5 x10 x5 x2</small></div>
                <button>Играть</button>
            </div>
            <div class="game-card" onclick="gameRocket()">
                <div><b>Rocket</b><br><small>Забирай ракету</small></div>
                <button>Играть</button>
            </div>
            <div class="game-card" onclick="gameMines()">
                <div><b>Mines</b><br><small>Открывай клетки</small></div>
                <button>Играть</button>
            </div>
            <div class="game-card" onclick="gameDice()">
                <div><b>Dice</b><br><small>Бросай кубик</small></div>
                <button>Играть</button>
            </div>
        </div>
        
        <div id="leaderboard-view" class="hidden">
            <div class="card"><div id="leaderboard-list"></div><div>Ваш рейтинг: <span id="user-rank">-</span></div></div>
        </div>
        
        <div id="profile-view" class="hidden">
            <div class="card">
                <div>⭐ <span id="profile-balance">0</span></div>
                <div>Уровень: <span id="profile-level">1</span></div>
                <div>XP: <span id="profile-xp">0</span></div>
                <div>Игр: <span id="games-played">0</span></div>
                <div>Побед: <span id="wins-count">0</span></div>
            </div>
        </div>
        
        <div id="referrals-view" class="hidden">
            <div class="card">
                <div>Рефералов: <span id="ref-count">0</span></div>
                <div>Заработано: <span id="ref-earned">0</span> ★</div>
                <input id="ref-link" readonly><br>
                <button onclick="copyRef()">Копировать ссылку</button>
            </div>
        </div>
    </div>
    
    <div class="nav">
        <div class="nav-item" onclick="showView('home')">🏠 Главная</div>
        <div class="nav-item" onclick="showView('leaderboard')">🏆 Лидеры</div>
        <div class="nav-item" onclick="showView('profile')">👤 Профиль</div>
        <div class="nav-item" onclick="showView('referrals')">👥 Рефералы</div>
    </div>
</div>

<script>
    let tg = window.Telegram.WebApp;
    tg.expand();
    let userId = tg.initDataUnsafe.user.id;
    
    async function call(method, data={}) {
        data.user_id = userId;
        let r = await fetch('/api/'+method, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
        return await r.json();
    }
    
    async function loadUser() {
        let u = await call('user');
        document.getElementById('balance').innerText = u.balance;
        document.getElementById('profile-balance').innerText = u.balance;
        document.getElementById('profile-level').innerText = u.level;
        document.getElementById('profile-xp').innerText = u.xp;
        document.getElementById('games-played').innerText = u.games_played;
        document.getElementById('wins-count').innerText = u.wins;
    }
    
    async function showView(view) {
        document.querySelectorAll('[id$="-view"]').forEach(v => v.classList.add('hidden'));
        document.getElementById(view+'-view').classList.remove('hidden');
        if(view === 'leaderboard') await loadLeaderboard();
        if(view === 'referrals') await loadReferrals();
    }
    
    async function loadLeaderboard() {
        let data = await call('leaderboard');
        let html = '';
        data.leaders.forEach((l,i) => { html += `<div class="leaderboard-item">${i+1}. ${l[1] || 'User'} ⭐ ${l[2]}</div>`; });
        document.getElementById('leaderboard-list').innerHTML = html;
        document.getElementById('user-rank').innerText = data.rank;
    }
    
    async function loadReferrals() {
        let data = await call('referrals');
        document.getElementById('ref-count').innerText = data.count;
        document.getElementById('ref-earned').innerText = data.earned;
        document.getElementById('ref-link').value = data.link;
    }
    
    async function gamePlinko() {
        let bet = prompt('Ставка:');
        if(!bet) return;
        let risk = prompt('Риск (low/medium/high):', 'medium');
        let res = await call('plinko', {bet:parseInt(bet), risk:risk});
        if(res.error) alert(res.error);
        else alert(`Выигрыш: ${res.win} ★ (x${res.multiplier})`);
        loadUser();
    }
    
    async function gameDice() {
        let bet = prompt('Ставка:');
        let guess = prompt('Число (1-6):');
        let res = await call('dice', {bet:parseInt(bet), guess:parseInt(guess)});
        if(res.error) alert(res.error);
        else if(res.won) alert(`Выпало ${res.rolled}! Выигрыш: ${res.win} ★`);
        else alert(`Выпало ${res.rolled}. Проигрыш`);
        loadUser();
    }
    
    async function gameRocket() {
        let bet = prompt('Ставка:');
        let res = await call('rocket_start', {bet:parseInt(bet)});
        if(res.error) { alert(res.error); return; }
        let mult = 1;
        let interval = setInterval(async () => {
            mult += 0.05;
            if(mult >= res.crash) {
                clearInterval(interval);
                alert('Ракета взорвалась!');
                loadUser();
                showView('home');
            }
        }, 200);
        setTimeout(() => {
            clearInterval(interval);
            let win = Math.floor(res.bet * mult);
            alert(`Вы забрали ${win} ★`);
            call('rocket_cashout', {bet:res.bet, multiplier:mult});
            loadUser();
            showView('home');
        }, 3000);
    }
    
    async function gameMines() {
        let bet = prompt('Ставка:');
        let mines = prompt('Мин (1-10):', '3');
        let res = await call('mines_start', {bet:parseInt(bet), mines:parseInt(mines)});
        if(res.error) { alert(res.error); return; }
        // упрощённый Mines для демо
        alert('Игра началась! Открывайте клетки (симуляция)');
        let opened = 0;
        while(true) {
            let action = prompt('1 - открыть клетку, 2 - забрать выигрыш');
            if(action == '2') {
                let cashout = await call('mines_cashout', {});
                alert(`Выигрыш: ${cashout.win} ★`);
                break;
            } else {
                let open = await call('mines_open', {});
                if(open.lost) { alert('Мина! Проигрыш'); break; }
                opened++;
                alert(`Открыто ${opened} клеток. Множитель: ${open.multiplier}x`);
            }
        }
        loadUser();
        showView('home');
    }
    
    function copyRef() {
        let inp = document.getElementById('ref-link');
        inp.select();
        document.execCommand('copy');
        alert('Скопировано');
    }
    
    loadUser();
    showView('home');
</script>
</body>
</html>
"""

# ============= API HANDLERS =============
async def api_user(request):
    data = await request.json()
    user = get_user(data['user_id'])
    return web.json_response({
        'balance': user[2], 'level': user[3], 'xp': user[4],
        'games_played': user[5], 'wins': user[6], 'max_win': user[8]
    })

async def api_leaderboard(request):
    data = await request.json()
    conn = sqlite3.connect('game_bot.db')
    c = conn.cursor()
    c.execute("SELECT user_id, username, balance FROM users ORDER BY balance DESC LIMIT 20")
    leaders = c.fetchall()
    c.execute("SELECT COUNT(*) + 1 FROM users WHERE balance > (SELECT balance FROM users WHERE user_id = ?)", (data['user_id'],))
    rank = c.fetchone()[0]
    conn.close()
    return web.json_response({'leaders': leaders, 'rank': rank})

async def api_referrals(request):
    data = await request.json()
    user = get_user(data['user_id'])
    code = user[9]
    link = f"https://t.me/{BOT_USERNAME}?start={code}"
    conn = sqlite3.connect('game_bot.db')
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users WHERE referrer_id = ?", (data['user_id'],))
    count = c.fetchone()[0]
    c.execute("SELECT SUM(earned) FROM referral_earnings WHERE user_id = ?", (data['user_id'],))
    earned = c.fetchone()[0] or 0
    conn.close()
    return web.json_response({'count': count, 'earned': earned, 'link': link})

async def api_plinko(request):
    data = await request.json()
    user = get_user(data['user_id'])
    if user[2] < data['bet']:
        return web.json_response({'error': 'Не хватает звёзд'})
    update_balance(data['user_id'], -data['bet'])
    mult = Games.plinko(data.get('risk', 'medium'), 12)
    win = int(data['bet'] * mult)
    if win > 0:
        update_balance(data['user_id'], win)
    return web.json_response({'multiplier': mult, 'win': win})

async def api_dice(request):
    data = await request.json()
    user = get_user(data['user_id'])
    if user[2] < data['bet']:
        return web.json_response({'error': 'Не хватает звёзд'})
    update_balance(data['user_id'], -data['bet'])
    rolled = Games.dice()
    won = (rolled == data['guess'])
    win = int(data['bet'] * 5) if won else 0
    if won:
        update_balance(data['user_id'], win)
    return web.json_response({'won': won, 'rolled': rolled, 'win': win})

async def api_rocket_start(request):
    data = await request.json()
    user = get_user(data['user_id'])
    if user[2] < data['bet']:
        return web.json_response({'error': 'Не хватает звёзд'})
    update_balance(data['user_id'], -data['bet'])
    crash = Games.rocket_crash()
    return web.json_response({'crash': crash, 'bet': data['bet']})

async def api_rocket_cashout(request):
    data = await request.json()
    win = int(data['bet'] * data['multiplier'])
    update_balance(data['user_id'], win)
    return web.json_response({'win': win})

async def api_mines_start(request):
    data = await request.json()
    user = get_user(data['user_id'])
    if user[2] < data['bet']:
        return web.json_response({'error': 'Не хватает звёзд'})
    update_balance(data['user_id'], -data['bet'])
    mines = Games.mines_board(data['mines'])
    return web.json_response({'mines': mines, 'bet': data['bet']})

async def api_mines_open(request):
    return web.json_response({'multiplier': 1.5, 'lost': False})

async def api_mines_cashout(request):
    return web.json_response({'win': 500})

# ============= TELEGRAM BOT =============
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

@dp.message(Command("start"))
async def start_cmd(message: types.Message):
    args = message.text.split()
    ref_code = args[1] if len(args) > 1 else None
    user = get_user(message.from_user.id)
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎮 Открыть игру", web_app=WebAppInfo(url=f"https://{os.environ.get('RENDER_EXTERNAL_URL', 'localhost')}"))]
    ])
    await message.answer(f"Добро пожаловать в RocketGame!\n⭐ Баланс: {user[2]} звёзд", reply_markup=keyboard)

# ============= MAIN =============
async def handle(request):
    return web.Response(text=HTML, content_type='text/html')

async def main():
    init_db()
    app = web.Application()
    app.router.add_get('/', handle)
    app.router.add_post('/api/user', api_user)
    app.router.add_post('/api/leaderboard', api_leaderboard)
    app.router.add_post('/api/referrals', api_referrals)
    app.router.add_post('/api/plinko', api_plinko)
    app.router.add_post('/api/dice', api_dice)
    app.router.add_post('/api/rocket_start', api_rocket_start)
    app.router.add_post('/api/rocket_cashout', api_rocket_cashout)
    app.router.add_post('/api/mines_start', api_mines_start)
    app.router.add_post('/api/mines_open', api_mines_open)
    app.router.add_post('/api/mines_cashout', api_mines_cashout)
    
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    
    asyncio.create_task(dp.start_polling(bot))
    print(f"Bot running on port {PORT}")
    await asyncio.Event().wait()

if __name__ == "__main__":
    asyncio.run(main())
