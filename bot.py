import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters
import sqlite3
import random
import string
from datetime import datetime

# Configure logging
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration - YOUR SETTINGS
CONFIG = {
    'WELCOME_BONUS': 5,  # USDT
    'REFERRAL_BONUS': 2,  # USDT per referral
    'TOKEN_SYMBOL': 'USDT',
    'ADMIN_ID': 7938080914,  # Your Admin ID
    
    # Your Required Channels/Groups
    'REQUIRED_CHANNELS': [
        '@Bep20_Announcement_channel',
        '@Bep20_group_chat',
        '@Airdrops_trendings_channel',
    ],
    
    # Channel Display Names (for buttons)
    'CHANNEL_NAMES': [
        'BEP20 Announcements',
        'BEP20 Community',
        'Airdrop Trends',
    ],
    
    # Social Media (You can update these later)
    'TWITTER_HANDLE': '@YourTwitter',
    'TWITTER_URL': 'https://twitter.com/YourTwitter',
}

# Database setup
def init_db():
    conn = sqlite3.connect('airdrop_bot.db')
    c = conn.cursor()
    
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY,
                  username TEXT,
                  email TEXT,
                  referral_code TEXT UNIQUE,
                  referred_by INTEGER,
                  balance REAL DEFAULT 0,
                  referral_count INTEGER DEFAULT 0,
                  wallet_address TEXT,
                  registration_step TEXT DEFAULT 'captcha',
                  captcha_answer TEXT,
                  twitter_username TEXT,
                  join_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  is_verified INTEGER DEFAULT 0,
                  is_banned INTEGER DEFAULT 0)''')
    
    conn.commit()
    conn.close()

def generate_referral_code():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))

def generate_captcha():
    """Generate a simple math captcha"""
    num1 = random.randint(1, 10)
    num2 = random.randint(1, 10)
    answer = num1 + num2
    question = f"What is {num1} + {num2}?"
    return question, str(answer)

def get_user(user_id):
    conn = sqlite3.connect('airdrop_bot.db')
    c = conn.cursor()
    c.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
    user = c.fetchone()
    conn.close()
    return user

def create_user(user_id, username, referred_by=None):
    conn = sqlite3.connect('airdrop_bot.db')
    c = conn.cursor()
    referral_code = generate_referral_code()
    
    try:
        c.execute('INSERT INTO users (user_id, username, referral_code, referred_by) VALUES (?, ?, ?, ?)',
                  (user_id, username, referral_code, referred_by))
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        conn.close()
        return False

def update_user_step(user_id, step):
    conn = sqlite3.connect('airdrop_bot.db')
    c = conn.cursor()
    c.execute('UPDATE users SET registration_step = ? WHERE user_id = ?', (step, user_id))
    conn.commit()
    conn.close()

def save_captcha_answer(user_id, answer):
    conn = sqlite3.connect('airdrop_bot.db')
    c = conn.cursor()
    c.execute('UPDATE users SET captcha_answer = ? WHERE user_id = ?', (answer, user_id))
    conn.commit()
    conn.close()

def save_email(user_id, email):
    conn = sqlite3.connect('airdrop_bot.db')
    c = conn.cursor()
    c.execute('UPDATE users SET email = ? WHERE user_id = ?', (email, user_id))
    conn.commit()
    conn.close()

def save_twitter(user_id, twitter):
    conn = sqlite3.connect('airdrop_bot.db')
    c = conn.cursor()
    c.execute('UPDATE users SET twitter_username = ? WHERE user_id = ?', (twitter, user_id))
    conn.commit()
    conn.close()

def complete_registration(user_id, referred_by=None):
    conn = sqlite3.connect('airdrop_bot.db')
    c = conn.cursor()
    c.execute('UPDATE users SET balance = ?, is_verified = 1, registration_step = ? WHERE user_id = ?',
              (CONFIG['WELCOME_BONUS'], 'completed', user_id))
    
    if referred_by:
        c.execute('UPDATE users SET balance = balance + ?, referral_count = referral_count + 1 WHERE user_id = ?',
                  (CONFIG['REFERRAL_BONUS'], referred_by))
    
    conn.commit()
    conn.close()

def set_wallet(user_id, wallet_address):
    conn = sqlite3.connect('airdrop_bot.db')
    c = conn.cursor()
    c.execute('UPDATE users SET wallet_address = ? WHERE user_id = ?', (wallet_address, user_id))
    conn.commit()
    conn.close()

def get_user_by_referral_code(ref_code):
    conn = sqlite3.connect('airdrop_bot.db')
    c = conn.cursor()
    c.execute('SELECT user_id FROM users WHERE referral_code = ?', (ref_code,))
    user = c.fetchone()
    conn.close()
    return user[0] if user else None

async def check_channel_membership(context, user_id, channel):
    """Check if user is member of a channel"""
    try:
        member = await context.bot.get_chat_member(channel, user_id)
        return member.status in ['member', 'administrator', 'creator']
    except:
        return False

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    username = update.effective_user.username or update.effective_user.first_name
    
    user = get_user(user_id)
    
    # Save referral code if provided
    referred_by = None
    if context.args:
        ref_code = context.args[0]
        referred_by = get_user_by_referral_code(ref_code)
    
    if not user:
        # Create new user
        create_user(user_id, username, referred_by)
        context.user_data['referred_by'] = referred_by
        
        # Generate and show captcha
        question, answer = generate_captcha()
        save_captcha_answer(user_id, answer)
        
        keyboard = [
            [InlineKeyboardButton("✅ I'm Human", callback_data='verify_human')]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            f"🤖 *Human Verification Required*\n\n"
            f"Please solve this simple math problem to continue:\n\n"
            f"❓ *{question}*\n\n"
            f"Click the button below and send your answer.",
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
    else:
        if user[12]:  # is_verified
            await update.message.reply_text(
                f"👋 Welcome back, {username}!\n\n"
                f"Use /menu to access all features."
            )
        else:
            # Continue registration process
            step = user[8]  # registration_step
            if step == 'captcha':
                question, answer = generate_captcha()
                save_captcha_answer(user_id, answer)
                
                keyboard = [
                    [InlineKeyboardButton("✅ I'm Human", callback_data='verify_human')]
                ]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                await update.message.reply_text(
                    f"🤖 *Human Verification Required*\n\n"
                    f"❓ *{question}*\n\n"
                    f"Click the button below and send your answer.",
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    user = get_user(user_id)
    
    if not user:
        await query.edit_message_text("Please use /start first!")
        return
    
    # Captcha verification
    if query.data == 'verify_human':
        update_user_step(user_id, 'awaiting_captcha')
        await query.edit_message_text(
            f"🤖 *Human Verification*\n\n"
            f"Please send your answer to the math problem as a number.\n\n"
            f"Example: If the answer is 5, just type: 5",
            parse_mode='Markdown'
        )
    
    # Check channels after captcha
    elif query.data == 'check_channels':
        # Check if user joined all channels
        all_joined = True
        not_joined = []
        
        for idx, channel in enumerate(CONFIG['REQUIRED_CHANNELS']):
            is_member = await check_channel_membership(context, user_id, channel)
            if not is_member:
                all_joined = False
                not_joined.append(CONFIG['CHANNEL_NAMES'][idx])
        
        if all_joined:
            update_user_step(user_id, 'twitter')
            keyboard = [
                [InlineKeyboardButton(f"🐦 Follow {CONFIG['TWITTER_HANDLE']}", url=CONFIG['TWITTER_URL'])],
                [InlineKeyboardButton("✅ I Followed", callback_data='twitter_done')]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                f"✅ *Great! All channels verified!*\n\n"
                f"📱 *Step 2: Follow us on Twitter*\n\n"
                f"1. Click the button below to follow our Twitter\n"
                f"2. Return here and click 'I Followed'",
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
        else:
            await query.answer(
                f"❌ Please join: {', '.join(not_joined)}",
                show_alert=True
            )
    
    # Twitter verification
    elif query.data == 'twitter_done':
        update_user_step(user_id, 'awaiting_twitter')
        await query.edit_message_text(
            f"🐦 *Twitter Verification*\n\n"
            f"Please send your Twitter username (without @)\n\n"
            f"Example: If your Twitter is @john_doe, send: john_doe",
            parse_mode='Markdown'
        )
    
    # Submit email
    elif query.data == 'submit_email':
        update_user_step(user_id, 'awaiting_email')
        await query.edit_message_text(
            f"📧 *Email Submission*\n\n"
            f"Please send your email address to complete registration.\n\n"
            f"Example: yourname@gmail.com",
            parse_mode='Markdown'
        )
    
    # Menu buttons
    elif query.data == 'balance':
        balance = user[5]
        ref_count = user[6]
        
        await query.edit_message_text(
            f"💰 *Your Balance*\n\n"
            f"Balance: *{balance} {CONFIG['TOKEN_SYMBOL']}*\n"
            f"Total Referrals: *{ref_count}*\n\n"
            f"Keep referring friends to earn more!",
            parse_mode='Markdown'
        )
    
    elif query.data == 'invite':
        ref_code = user[3]
        bot_username = context.bot.username
        referral_link = f"https://t.me/{bot_username}?start={ref_code}"
        balance = user[5]
        ref_count = user[6]
        
        await query.edit_message_text(
            f"👥 *Invite & Earn*\n\n"
            f"Your Referral Link:\n`{referral_link}`\n\n"
            f"📊 Your Stats:\n"
            f"• Current Balance: {balance} {CONFIG['TOKEN_SYMBOL']}\n"
            f"• Total Referrals: {ref_count}\n"
            f"• Earnings from Referrals: {ref_count * CONFIG['REFERRAL_BONUS']} {CONFIG['TOKEN_SYMBOL']}\n\n"
            f"🎁 Rewards:\n"
            f"• You earn: {CONFIG['REFERRAL_BONUS']} {CONFIG['TOKEN_SYMBOL']} per referral\n"
            f"• Your friend gets: {CONFIG['WELCOME_BONUS']} {CONFIG['TOKEN_SYMBOL']}\n\n"
            f"Share your link now!",
            parse_mode='Markdown'
        )
    
    elif query.data == 'set_wallet':
        await query.edit_message_text(
            f"💳 *Set BSC Wallet Address*\n\n"
            f"Please send your BEP20/BSC wallet address in the next message.\n\n"
            f"Format: 0x...\n\n"
            f"⚠️ Make sure the address is correct!\n"
            f"We support Binance Smart Chain (BSC) only.",
            parse_mode='Markdown'
        )
        context.user_data['awaiting_wallet'] = True
    
    elif query.data == 'withdraw':
        await query.edit_message_text(
            f"💸 *Withdrawal*\n\n"
            f"❌ *Not Available Yet*\n\n"
            f"Withdrawals will be available soon.\n"
            f"Keep earning and inviting friends!\n\n"
            f"Minimum withdrawal will be announced later.",
            parse_mode='Markdown'
        )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user = get_user(user_id)
    
    if not user:
        await update.message.reply_text("Please use /start first!")
        return
    
    step = user[8]  # registration_step
    
    # Handle captcha answer
    if step == 'awaiting_captcha':
        user_answer = update.message.text.strip()
        correct_answer = user[9]  # captcha_answer
        
        if user_answer == correct_answer:
            update_user_step(user_id, 'channels')
            
            # Create channel join buttons
            keyboard = []
            for idx, channel in enumerate(CONFIG['REQUIRED_CHANNELS']):
                keyboard.append([InlineKeyboardButton(
                    f"📢 Join {CONFIG['CHANNEL_NAMES'][idx]}", 
                    url=f"https://t.me/{channel[1:]}"
                )])
            
            keyboard.append([InlineKeyboardButton("✅ I Joined All", callback_data='check_channels')])
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(
                f"✅ *Correct! You're human!*\n\n"
                f"📢 *Required: Join our channels/groups*\n\n"
                f"Please join ALL channels below to continue:\n\n"
                f"After joining all channels, click 'I Joined All'",
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
        else:
            # Generate new captcha
            question, answer = generate_captcha()
            save_captcha_answer(user_id, answer)
            
            keyboard = [
                [InlineKeyboardButton("🔄 Try Again", callback_data='verify_human')]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(
                f"❌ *Wrong answer!*\n\n"
                f"New question: *{question}*\n\n"
                f"Click the button below to try again.",
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
    
    # Handle Twitter username
    elif step == 'awaiting_twitter':
        twitter_username = update.message.text.strip().replace('@', '')
        save_twitter(user_id, twitter_username)
        
        keyboard = [
            [InlineKeyboardButton("📧 Submit Email", callback_data='submit_email')]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            f"✅ *Twitter saved: @{twitter_username}*\n\n"
            f"📧 *Final Step: Submit your email*\n\n"
            f"Click the button below to continue.",
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
    
    # Handle email
    elif step == 'awaiting_email':
        email = update.message.text.strip()
        
        # Basic email validation
        if '@' in email and '.' in email:
            save_email(user_id, email)
            
            # Complete registration
            referred_by = context.user_data.get('referred_by')
            complete_registration(user_id, referred_by)
            
            # Notify referrer if any
            if referred_by:
                try:
                    referrer = get_user(referred_by)
                    await context.bot.send_message(
                        referred_by,
                        f"🎉 Great news! Someone joined using your referral link!\n"
                        f"You earned {CONFIG['REFERRAL_BONUS']} {CONFIG['TOKEN_SYMBOL']}!"
                    )
                except:
                    pass
            
            # Show success message
            keyboard = [
                [InlineKeyboardButton("💰 Balance", callback_data='balance'),
                 InlineKeyboardButton("👥 Invite", callback_data='invite')],
                [InlineKeyboardButton("💳 Set Wallet (BSC)", callback_data='set_wallet')],
                [InlineKeyboardButton("💸 Withdrawal", callback_data='withdraw')]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(
                f"🎉 *Welcome to our Airdrop!*\n\n"
                f"✅ Registration Successful!\n"
                f"💰 {CONFIG['WELCOME_BONUS']} {CONFIG['TOKEN_SYMBOL']} has been added to your balance!\n\n"
                f"📊 Your Balance: *{CONFIG['WELCOME_BONUS']} {CONFIG['TOKEN_SYMBOL']}*\n\n"
                f"Use the menu below to manage your account:",
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                f"❌ Invalid email format!\n\n"
                f"Please send a valid email address.\n"
                f"Example: yourname@gmail.com"
            )
    
    # Handle wallet address
    elif context.user_data.get('awaiting_wallet'):
        wallet_address = update.message.text.strip()
        
        if wallet_address.startswith('0x') and len(wallet_address) == 42:
            set_wallet(user_id, wallet_address)
            context.user_data['awaiting_wallet'] = False
            
            keyboard = [
                [InlineKeyboardButton("💰 Balance", callback_data='balance'),
                 InlineKeyboardButton("👥 Invite", callback_data='invite')],
                [InlineKeyboardButton("💳 Set Wallet (BSC)", callback_data='set_wallet')],
                [InlineKeyboardButton("💸 Withdrawal", callback_data='withdraw')]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(
                f"✅ *BSC Wallet Address Saved!*\n\n"
                f"Your wallet: `{wallet_address}`\n\n"
                f"You can now withdraw when available!",
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                f"❌ Invalid BSC wallet address!\n\n"
                f"Please send a valid BEP20/BSC address starting with 0x\n"
                f"Example: 0x1234...abcd"
            )

async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user = get_user(user_id)
    
    if not user or not user[12]:  # not verified
        await update.message.reply_text("Please complete registration first using /start")
        return
    
    keyboard = [
        [InlineKeyboardButton("💰 Balance", callback_data='balance'),
         InlineKeyboardButton("👥 Invite", callback_data='invite')],
        [InlineKeyboardButton("💳 Set Wallet (BSC)", callback_data='set_wallet')],
        [InlineKeyboardButton("💸 Withdrawal", callback_data='withdraw')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        f"📋 *Main Menu*\n\nChoose an option below:",
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

# Admin commands
async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id != CONFIG['ADMIN_ID']:
        return
    
    conn = sqlite3.connect('airdrop_bot.db')
    c = conn.cursor()
    c.execute('SELECT COUNT(*) FROM users WHERE is_verified = 1')
    verified_users = c.fetchone()[0]
    c.execute('SELECT COUNT(*) FROM users WHERE is_verified = 0')
    pending_users = c.fetchone()[0]
    c.execute('SE
