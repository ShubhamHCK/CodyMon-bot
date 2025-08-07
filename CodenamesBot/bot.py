import random
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Updater, CommandHandler, CallbackContext, CallbackQueryHandler,
    MessageHandler, Filters, JobQueue
)
from datetime import datetime, timedelta

# Set up logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Game state
class GameState:
    def __init__(self):
        self.words = []
        self.roles = []  # 'red', 'blue', 'neutral', 'assassin'
        self.current_turn = 'red'
        self.red_master = None
        self.blue_master = None
        self.red_agents = []
        self.blue_agents = []
        self.revealed = [False] * 25
        self.game_active = False
        self.game_started = False
        self.current_hint = None
        self.remaining_guesses = 0
        self.hint_giver = None
        self.guess_timer = None
        self.hint_timer = None

game_state = GameState()

# ========== NEW MISSING FUNCTIONS ADDED HERE ==========

def start(update: Update, context: CallbackContext):
    """Send welcome message when the command /start is issued."""
    update.message.reply_text(
        "🎮 Welcome to Codenames Bot! 🎮\n\n"
        "🔹 How to Play:\n"
        "1. /newgame - Create new game\n"
        "2. /join_master - Become spymaster\n"
        "3. /join_agent - Become field agent\n"
        "4. /startgame - Begin gameplay\n\n"
        "📜 Game Rules:\n"
        "- Spymasters give hints (e.g., 'fruit 2')\n"
        "- Agents guess words from grid\n"
        "- Avoid the assassin! ☠️\n\n"
        "Type /help for more info!"
    )

def help_command(update: Update, context: CallbackContext):
    """Send help message when the command /help is issued."""
    update.message.reply_text(
        "🆘 Codenames Bot Help 🆘\n\n"
        "🔸 Game Setup:\n"
        "/newgame - Create new game\n"
        "/join_master - Become spymaster\n"
        "/join_agent - Become field agent\n"
        "/startgame - Begin gameplay\n\n"
        "🔸 Gameplay:\n"
        "/hint [word] [number] - Give clue (masters)\n"
        "Just type words to guess (agents)\n"
        "/skip - Skip turn\n"
        "/end - End game\n\n"
        "⏱️ Timers:\n"
        "- 3 mins for hints\n"
        "- 5 mins for guesses"
    )

def skip_turn(update: Update, context: CallbackContext):
    """Handle /skip command to manually skip turn"""
    if not game_state.game_active:
        update.message.reply_text("No active game to skip!")
        return
    
    user_id = update.message.from_user.id
    current_master = game_state.red_master if game_state.current_turn == 'red' else game_state.blue_master
    
    if user_id != current_master:
        update.message.reply_text("Only the current master can skip the turn!")
        return
    
    skip_turn_auto(context)

# ========== CONTINUATION OF ORIGINAL CODE ==========

# Load words from file
def load_words():
    with open('codenames_words_final.txt', 'r', encoding='utf-8') as f:
        words = [line.strip() for line in f if line.strip()]
    return words

# Start a new game
def new_game(update: Update, context: CallbackContext):
    if game_state.game_active:
        update.message.reply_text("A game is already in progress! Use /end to end it first.")
        return
    
    all_words = load_words()
    game_state.words = random.sample(all_words, 25)
    
    # Assign roles: 9 red, 8 blue, 7 neutral, 1 assassin
    game_state.roles = ['red']*9 + ['blue']*8 + ['neutral']*7 + ['assassin']
    random.shuffle(game_state.roles)
    
    game_state.current_turn = 'red'
    game_state.revealed = [False] * 25
    game_state.game_active = True
    game_state.game_started = False
    game_state.current_hint = None
    game_state.remaining_guesses = 0
    
    # Reset player lists
    game_state.red_master = None
    game_state.blue_master = None
    game_state.red_agents = []
    game_state.blue_agents = []
    
    update.message.reply_text(
        "New game created!\n\n"
        "Masters should /join_master\n"
        "Agents should /join_agent\n\n"
        "When ready, use /startgame to begin!"
    )

# Start the actual gameplay
def start_game(update: Update, context: CallbackContext):
    if not game_state.game_active:
        update.message.reply_text("No active game. Create one with /newgame")
        return
    
    if game_state.game_started:
        update.message.reply_text("Game has already started!")
        return
    
    if game_state.red_master is None or game_state.blue_master is None:
        update.message.reply_text("Need both Red and Blue masters to start!")
        return
    
    game_state.game_started = True
    
    # Send word grid to all agents
    for agent in game_state.red_agents + game_state.blue_agents:
        send_word_grid(agent, context)
    
    # Send keycards to masters
    send_keycard(game_state.red_master, context)
    send_keycard(game_state.blue_master, context)
    
    # Announce game start
    broadcast(context, "Game started! Red team's turn to give a hint.")
    prompt_hint(context)

# Join as master
def join_master(update: Update, context: CallbackContext):
    if not game_state.game_active:
        update.message.reply_text("No active game. Start one with /newgame")
        return
    
    keyboard = [
        [InlineKeyboardButton("Red Master", callback_data='red_master')],
        [InlineKeyboardButton("Blue Master", callback_data='blue_master')],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    update.message.reply_text('Choose your team:', reply_markup=reply_markup)

# Join as agent
def join_agent(update: Update, context: CallbackContext):
    if not game_state.game_active:
        update.message.reply_text("No active game. Start one with /newgame")
        return
    
    keyboard = [
        [InlineKeyboardButton("Red Agent", callback_data='red_agent')],
        [InlineKeyboardButton("Blue Agent", callback_data='blue_agent')],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    update.message.reply_text('Choose your team:', reply_markup=reply_markup)

# Button handler
def button(update: Update, context: CallbackContext):
    query = update.callback_query
    user_id = query.from_user.id
    username = query.from_user.username or str(user_id)
    
    if query.data == 'red_master':
        game_state.red_master = user_id
        query.edit_message_text(f"@{username} is now the Red Master!")
        if game_state.game_started:
            send_keycard(user_id, context)
    elif query.data == 'blue_master':
        game_state.blue_master = user_id
        query.edit_message_text(f"@{username} is now the Blue Master!")
        if game_state.game_started:
            send_keycard(user_id, context)
    elif query.data == 'red_agent':
        if user_id not in game_state.red_agents:
            game_state.red_agents.append(user_id)
        query.edit_message_text(f"@{username} joined as Red Agent!")
        if game_state.game_started:
            send_word_grid(user_id, context)
    elif query.data == 'blue_agent':
        if user_id not in game_state.blue_agents:
            game_state.blue_agents.append(user_id)
        query.edit_message_text(f"@{username} joined as Blue Agent!")
        if game_state.game_started:
            send_word_grid(user_id, context)

# Send word grid to players
def send_word_grid(user_id, context: CallbackContext):
    grid = "🟦 Current Word Grid 🟦\n\n"
    for i in range(25):
        if game_state.revealed[i]:
            role = game_state.roles[i]
            if role == 'red':
                grid += f"🔴 {game_state.words[i]}\n"
            elif role == 'blue':
                grid += f"🔵 {game_state.words[i]}\n"
            elif role == 'assassin':
                grid += f"☠️ {game_state.words[i]}\n"
            else:
                grid += f"⚪ {game_state.words[i]}\n"
        else:
            grid += f"⬜ {game_state.words[i]}\n"
        
        if (i+1) % 5 == 0:
            grid += "\n"
    
    context.bot.send_message(chat_id=user_id, text=grid)

# Send keycard to masters
def send_keycard(user_id, context: CallbackContext):
    keycard = "🟥 MASTER KEYCARD (SECRET!) 🟦\n\n"
    for i in range(25):
        role = game_state.roles[i]
        if role == 'red':
            keycard += f"🔴 {game_state.words[i]}\n"
        elif role == 'blue':
            keycard += f"🔵 {game_state.words[i]}\n"
        elif role == 'assassin':
            keycard += f"☠️ {game_state.words[i]}\n"
        else:
            keycard += f"⚪ {game_state.words[i]}\n"
        
        if (i+1) % 5 == 0:
            keycard += "\n"
    
    context.bot.send_message(chat_id=user_id, text=keycard)

# Prompt current master for hint
def prompt_hint(context: CallbackContext):
    master = game_state.red_master if game_state.current_turn == 'red' else game_state.blue_master
    context.bot.send_message(
        chat_id=master,
        text=f"🕵️‍♂️ Provide your hint in this format:\n"
             f"'word number' (e.g., 'animals 3')\n\n"
             f"You have 3 minutes to submit using /hint!"
    )
    
    # Set 3-minute timer
    game_state.hint_timer = context.job_queue.run_once(
        hint_timeout, 
        180,  # 3 minutes
        context=context
    )

# Handle hint timeout
def hint_timeout(context: CallbackContext):
    if game_state.current_hint is None:
        current_team = game_state.current_turn
        broadcast(
            context, 
            f"⏰ Time's up! {current_team.capitalize()} team didn't provide a hint. Turn skipped."
        )
        skip_turn_auto(context)

# Process master's hint
def process_hint(update: Update, context: CallbackContext):
    user_id = update.message.from_user.id
    current_master = game_state.red_master if game_state.current_turn == 'red' else game_state.blue_master
    
    if user_id != current_master:
        update.message.reply_text("❌ Only the current team's master can give hints!")
        return
    
    if game_state.current_hint is not None:
        update.message.reply_text("⚠️ A hint has already been given for this turn!")
        return
    
    try:
        text = update.message.text.strip()
        if text.startswith('/hint'):
            text = text[5:].strip()
        hint_word, hint_num = text.rsplit(maxsplit=1)
        hint_num = int(hint_num)
        
        if hint_num < 1:
            raise ValueError
        
        game_state.current_hint = (hint_word.lower(), hint_num)
        game_state.remaining_guesses = hint_num + 1  # Allow N+1 guesses
        game_state.hint_giver = user_id
        
        # Cancel hint timer
        if game_state.hint_timer:
            game_state.hint_timer.schedule_removal()
            game_state.hint_timer = None
        
        # Announce hint to team
        current_team = game_state.current_turn
        team_agents = game_state.red_agents if current_team == 'red' else game_state.blue_agents
        
        broadcast(
            context,
            f"🎯 {current_team.capitalize()} team's hint: '{hint_word} {hint_num}'\n\n"
            f"You have 5 minutes to guess {hint_num} words (can guess {hint_num+1}).\n"
            f"Type the words from the grid one at a time."
        )
        
        # Set 5-minute timer
        game_state.guess_timer = context.job_queue.run_once(
            guess_timeout, 
            300,  # 5 minutes
            context=context
        )
        
    except ValueError:
        update.message.reply_text("❌ Invalid hint format! Use '/hint word number' (e.g., '/hint animals 3')")

# Handle guess timeout
def guess_timeout(context: CallbackContext):
    current_team = game_state.current_turn
    broadcast(
        context, 
        f"⏰ Time's up for {current_team} team's guessing phase!"
    )
    skip_turn_auto(context)

# Process agent's guess
def process_guess(update: Update, context: CallbackContext):
    if game_state.current_hint is None:
        return
    
    user_id = update.message.from_user.id
    current_team = game_state.current_turn
    is_red_agent = user_id in game_state.red_agents
    is_blue_agent = user_id in game_state.blue_agents
    
    # Verify the guesser is from current team
    if (current_team == 'red' and not is_red_agent) or (current_team == 'blue' and not is_blue_agent):
        return
    
    guessed_word = update.message.text.strip().lower()
    
    # Find the word in grid
    found_index = -1
    for i, word in enumerate(game_state.words):
        if word.lower() == guessed_word and not game_state.revealed[i]:
            found_index = i
            break
    
    if found_index == -1:
        update.message.reply_text("❌ Word not found in grid or already revealed!")
        return
    
    # Process the guess
    game_state.revealed[found_index] = True
    role = game_state.roles[found_index]
    
    # Update word grid for everyone
    update_word_grids(context)
    
    # Check result
    if role == current_team:
        # Correct guess
        game_state.remaining_guesses -= 1
        if game_state.remaining_guesses <= 0:
            broadcast(context, f"✅ Correct guess! No more guesses allowed. Turn ends.")
            skip_turn_auto(context)
        else:
            broadcast(context, f"✅ Correct guess! {game_state.remaining_guesses} guesses remaining.")
    elif role == 'assassin':
        # Game over!
        broadcast(context, f"☠️ Assassin revealed! {current_team.capitalize()} team loses!")
        end_game_auto(context)
    elif role == 'neutral':
        # Wrong guess - turn ends
        broadcast(context, "⚪ Neutral word revealed! Turn ends.")
        skip_turn_auto(context)
    else:
        # Opponent's word - turn ends
        broadcast(context, f"🔵 Opponent's word revealed! Turn ends.")
        skip_turn_auto(context)

# Skip turn automatically
def skip_turn_auto(context: CallbackContext):
    if game_state.guess_timer:
        game_state.guess_timer.schedule_removal()
        game_state.guess_timer = None
    
    game_state.current_turn = 'blue' if game_state.current_turn == 'red' else 'red'
    game_state.current_hint = None
    game_state.remaining_guesses = 0
    
    broadcast(
        context,
        f"🔄 Now it's {game_state.current_turn.capitalize()} team's turn to give a hint!"
    )
    prompt_hint(context)

# Update word grids for all players
def update_word_grids(context: CallbackContext):
    # Update agents
    for agent in game_state.red_agents + game_state.blue_agents:
        send_word_grid(agent, context)
    
    # Update masters
    send_keycard(game_state.red_master, context)
    send_keycard(game_state.blue_master, context)

# Broadcast message to all players
def broadcast(context: CallbackContext, message: str):
    all_players = [game_state.red_master, game_state.blue_master] + game_state.red_agents + game_state.blue_agents
    for player in set(all_players):  # Remove duplicates
        if player:
            try:
                context.bot.send_message(chat_id=player, text=message)
            except Exception as e:
                logger.error(f"Failed to send to {player}: {e}")

# End game automatically
def end_game_auto(context: CallbackContext):
    if game_state.hint_timer:
        game_state.hint_timer.schedule_removal()
    if game_state.guess_timer:
        game_state.guess_timer.schedule_removal()
    
    game_state.game_active = False
    game_state.game_started = False
    broadcast(context, "🛑 Game over! Use /newgame to start a new one.")

# End game command
def end_game(update: Update, context: CallbackContext):
    if not game_state.game_active:
        update.message.reply_text("No active game to end!")
        return
    
    user_id = update.message.from_user.id
    if user_id not in [game_state.red_master, game_state.blue_master]:
        update.message.reply_text("Only masters can end the game!")
        return
    
    end_game_auto(context)
    update.message.reply_text("Game ended by command.")

def error(update: Update, context: CallbackContext):
    """Log Errors caused by Updates."""
    logger.warning('Update "%s" caused error "%s"', update, context.error)

def main():
    # Create the Updater and pass it your bot's token.
    updater = Updater("7679159316:AAFkKd98zbWHguD0sPmFP43OjVxfRPJNG6g", use_context=True)

    # Get the dispatcher to register handlers
    dp = updater.dispatcher

    # Command handlers
    dp.add_handler(CommandHandler("start", start))
    dp.add_handler(CommandHandler("help", help_command))
    dp.add_handler(CommandHandler("newgame", new_game))
    dp.add_handler(CommandHandler("join_master", join_master))
    dp.add_handler(CommandHandler("join_agent", join_agent))
    dp.add_handler(CommandHandler("startgame", start_game))
    dp.add_handler(CommandHandler("skip", skip_turn))
    dp.add_handler(CommandHandler("end", end_game))
    dp.add_handler(CommandHandler("hint", process_hint))

    # Message handlers
    dp.add_handler(MessageHandler(Filters.text & ~Filters.command, process_guess))
    
    # Button handler
    dp.add_handler(CallbackQueryHandler(button))

    # Log all errors
    dp.add_error_handler(error)

    # Start the Bot
    updater.start_polling()

    # Run the bot until you press Ctrl-C
    updater.idle()

if __name__ == '__main__':
    main()