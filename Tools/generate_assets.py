#!/usr/bin/env python3
"""Generates every image asset used by the Stickers app.

Outputs (all committed to the repo, so Xcode needs nothing extra):
  Shared/StickerLibrary/catalog.json      sticker packs, names, emojis, keywords
  Shared/StickerLibrary/png/*.png         512x512 transparent stickers (copy, drag, iMessage)
  Shared/StickerLibrary/webp/*.webp       512x512 WebP stickers, <= 100 KB (WhatsApp)
  Shared/StickerLibrary/tray/*.png        96x96 tray icons, <= 50 KB (WhatsApp)
  Stickers/Assets.xcassets                app icon, hero, category banners, clouds
  StickersMessages/Assets.xcassets        iMessage app icon

Sticker art:
  - Microsoft Fluent Emoji 3D (MIT license), pinned to one commit.
  - Text stickers drawn with the Fredoka font (SIL Open Font License).
  - Illustrations cut from Design/LandingPage-reference.png.
  - Love stickers cut from Design/Love-sheet-1.png and Love-sheet-2.png.
  - Friendship stickers from the transparent PNGs in Design/Friendship/.
  - Sisters stickers from Design/Sisters/ (one PNG and two sticker sheets).

Usage:  python3 Tools/generate_assets.py      (needs Pillow with WebP support, numpy, scipy)
"""
from __future__ import annotations

import io
import json
import math
import shutil
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
DESIGN = ROOT / "Design"
CACHE = ROOT / "Tools" / ".cache"
LIBRARY = ROOT / "Shared" / "StickerLibrary"
APP_ASSETS = ROOT / "Stickers" / "Assets.xcassets"
MSG_ASSETS = ROOT / "StickersMessages" / "Assets.xcassets"

FLUENT_COMMIT = "1ffb34c752ecf5d402f04cfb4b392c77f57c54bc"
FLUENT_RAW = f"https://raw.githubusercontent.com/microsoft/fluentui-emoji/{FLUENT_COMMIT}/assets/"
FONT_URL = ("https://raw.githubusercontent.com/google/fonts/47d54ca1ebb14fd864695f1d39dc734f39017c33/"
            "ofl/fredoka/Fredoka%5Bwdth%2Cwght%5D.ttf")

STICKER_SIZE = 512             # WhatsApp: exactly 512x512. iMessage: 300...618 px.
TRAY_SIZE = 96                 # WhatsApp tray icon: exactly 96x96.
MAX_WEBP_BYTES = 100 * 1024    # WhatsApp static sticker limit.
MAX_TRAY_BYTES = 50 * 1024     # WhatsApp tray icon limit.
MAX_PNG_BYTES = 500 * 1024     # iMessage MSSticker limit.
OUTLINE = 12                   # White die-cut border (WhatsApp recommends ~8 px).
MARGIN = 22                    # Empty space around the outline.
SHEET_MARGIN = 10              # Wide sheet stickers use less space, so they show bigger.

# Crop boxes inside Design/LandingPage-reference.png (853 x 1844 px).
HERO_BOX = (0, 0, 853, 460)
CLOUDS_BOX = (0, 1700, 853, 1844)
HERO_CHARACTER_BOX = (10, 60, 468, 452)
BANNER_BOXES = {
    "love": (18, 582, 250, 738),
    "friendship": (18, 760, 250, 916),
    "sisters": (18, 938, 250, 1098),
    "family": (18, 1122, 250, 1292),
    "feelings": (18, 1316, 250, 1486),
    "selfcare": (18, 1510, 250, 1696),
}


# Sisters sticker sheets (Design/Sisters/): row bands and how many stickers each row holds.
SIS_A, SIS_A_ROWS = "Sisters/sheet-1.jpg", [(0, 512, 5), (512, 1024, 5)]
SIS_B, SIS_B_ROWS = "Sisters/sheet-2.jpg", [(0, 395, 4), (395, 750, 4), (750, 1100, 2)]


# --------------------------------------------------------------------------- sticker specs

def emoji(folder, emojis, name, keywords="", skin=False):
    return {"kind": "fluent", "folder": folder, "skin": skin, "emojis": emojis.split(),
            "name": name, "keywords": keywords}


def text(label, emojis, name, keywords="", style="bubble"):
    return {"kind": "text", "label": label, "style": style, "emojis": emojis.split(),
            "name": name, "keywords": keywords}


def art(box, emojis, name, keywords=""):
    return {"kind": "art", "box": box, "emojis": emojis.split(), "name": name, "keywords": keywords}


def png(file, emojis, name, keywords, label=None, description=None, index=None, count=None, solid=None):
    """A sticker drawn on a transparent background, stored in Design/. For a transparent
    sheet holding several stickers, `index` picks one (reading order, 0-based) and `count`
    says how many stickers the sheet holds, so stickers that touch can be told apart.
    `solid` (1...255) is for a file whose transparency is blurry: only pixels at least this
    opaque count as sticker, holes inside are filled, and die_cut draws a clean border."""
    return {"kind": "png", "file": file, "index": index, "count": count, "solid": solid, "emojis": emojis.split(),
            "name": name, "keywords": keywords, "label": label, "description": description}


def grid(file, rows, index, emojis, name, keywords, label=None, description=None):
    """Sticker number `index` (reading order) from a sticker sheet laid out in rows.
    `rows` lists (top, bottom, columns) in sheet pixels; each row is split into equal columns."""
    return {"kind": "grid", "file": file, "rows": rows, "index": index, "emojis": emojis.split(),
            "name": name, "keywords": keywords, "label": label, "description": description}


def sheet(file, index, emojis, name, keywords, label=None, description=None):
    """Sticker number `index` (reading order, 0-based) cut out of a sticker sheet in Design/."""
    return {"kind": "sheet", "file": file, "index": index, "emojis": emojis.split(), "name": name,
            "keywords": keywords, "label": label, "description": description}


PACKS = [
    {
        "id": "love", "title": "Love", "subtitle": "Hearts, hugs and sweet notes",
        "tint": "#F2559A", "top": "#FFE1EE", "bottom": "#FFF4F9", "ink": ["#FF6FAE", "#E0368A"],
        "tray": "Red heart",
        "free": "all",
        "stickers": [
            sheet("Love-sheet-1.png", 0, "❤️ 🧸", "Love You", "love you teddy bear heart", label="Love You"),
            sheet("Love-sheet-1.png", 1, "💐 💕", "Lots of Love", "lots of love flowers tulips bouquet", label="Lots of Love"),
            sheet("Love-sheet-1.png", 2, "🤗 🐰", "Sending Hugs", "sending hugs bunny heart", label="Sending Hugs"),
            sheet("Love-sheet-1.png", 3, "🤗 🐱", "Big Hugs", "big hugs kittens cats scarf", label="Big Hugs"),
            sheet("Love-sheet-1.png", 4, "💌 💕", "You Are Loved", "you are loved letter envelope hearts", label="You Are Loved"),
            sheet("Love-sheet-1.png", 5, "😘 💕", "Hugs and Kisses", "hugs kisses hearts", label="Hugs & Kisses"),
            sheet("Love-sheet-1.png", 6, "🎈 🐶", "Love Always", "love always puppy balloon", label="Love Always"),
            sheet("Love-sheet-1.png", 7, "🎁 ❤️", "With Love", "with love gift present box", label="With Love"),
            sheet("Love-sheet-1.png", 8, "😘 💋", "XOXO", "xoxo hugs kisses bow", label="XOXO"),
            sheet("Love-sheet-1.png", 9, "☕ 💭", "Thinking of You", "thinking of you cocoa mug", label="Thinking of You"),
            sheet("Love-sheet-2.png", 0, "❤️ 🧸", "Love You More", "love you more teddy bear", label="Love You More"),
            sheet("Love-sheet-2.png", 1, "💕 🐱", "Together Forever", "together forever kittens cats couple", label="Together Forever"),
            sheet("Love-sheet-2.png", 2, "❤️ 🐰", "I Love You", "i love you bunny heart", label="I Love You"),
            sheet("Love-sheet-2.png", 3, "💖 🐶", "Sweetheart", "sweetheart puppy heart", label="Sweetheart"),
            sheet("Love-sheet-2.png", 4, "💌 🧸", "Be Mine", "be mine teddy bear letter", label="Be Mine"),
            sheet("Love-sheet-2.png", 5, "💕 😊", "Happy Hearts", "happy hearts smiling cute",
                  description="Three smiling hearts in pink and purple with white flowers"),
            sheet("Love-sheet-2.png", 6, "💘 😊", "Flying Heart", "flying heart wings happy",
                  description="A happy pink heart with little wings flying among hearts and clouds"),
            sheet("Love-sheet-2.png", 7, "😘 💕", "Blowing Kisses", "blowing kisses kiss heart",
                  description="A pink heart blowing a kiss with small hearts floating away"),
            sheet("Love-sheet-2.png", 8, "💐 💕", "Heart Bouquet", "heart bouquet flowers gift",
                  description="A bouquet of pink, red and purple hearts wrapped with a pink bow"),
            sheet("Love-sheet-2.png", 9, "🤗 ❤️", "Heart Hug", "heart hug hugging cute",
                  description="A red heart hugging a pink heart, both smiling, with flowers"),
        ],
    },
    {
        "id": "lovers", "title": "Lovers", "subtitle": "Cute love for two",
        "tint": "#C94F6D", "top": "#FDE4E7", "bottom": "#FFF5F6", "ink": ["#E57C93", "#A8364F"],
        "tray": "Revolving hearts", "banner_sticker": 7,
        "free": "all",
        "stickers": [
            png("Lovers/sheet-1.png", "🧋 💕", "We Match", "we match bubble tea boba", count=15, index=1,
                label="We Match"),
            png("Lovers/sheet-1.png", "🐱 ♾️", "Forever", "forever cats hug", count=15, index=2,
                label="Forever"),
            png("Lovers/sheet-1.png", "🔐 💘", "Locked", "locked heart lock key", count=15, index=5,
                label="Locked"),
            png("Lovers/sheet-1.png", "🐧 😊", "So Happy", "so happy penguins", count=15, index=7,
                label="So Happy"),
            png("Lovers/sheet-1.png", "🌈 ☁️", "Dream Team", "dream team rainbow clouds", count=15, index=8,
                label="Dream Team"),
            png("Lovers/sheet-1.png", "🐱 💞", "Sweethearts", "sweethearts cats", count=15, index=11,
                label="Sweethearts"),
            png("Lovers/sheet-1.png", "🐦 💕", "True Love", "true love birds", count=15, index=12,
                label="True Love"),
            png("Lovers/sheet-2.png", "😉 🤗", "Wink Hug", "wink hug cuddle couple", count=9, index=0,
                description="A couple cuddling cheek to cheek and winking, with hearts"),
            png("Lovers/sheet-2.png", "😘 💕", "Cheek Kiss", "cheek kiss couple", count=9, index=1,
                description="A boy kissing a happy girl on the cheek"),
            png("Lovers/sheet-2.png", "🫶 💗", "Heart Hands", "heart hands couple love", count=9, index=2,
                description="A couple making a heart with their hands"),
            png("Lovers/sheet-2.png", "🥰 💕", "Head Pat", "head pat cute couple", count=9, index=3,
                description="A boy patting a smiling girl on the head"),
            png("Lovers/sheet-2.png", "😎 ✌️", "Cool Couple", "cool couple sunglasses peace", count=9, index=4,
                description="A couple in sunglasses, pointing and making a peace sign"),
            png("Lovers/sheet-2.png", "😴 💤", "Sleepy Cuddle", "sleepy cuddle sleep good night", count=9, index=5,
                description="A couple sleeping together under a pink blanket"),
            png("Lovers/sheet-2.png", "😮 ❗", "Surprised Together", "surprised wow omg couple", count=9, index=6,
                description="A surprised couple holding their faces"),
            png("Lovers/sheet-2.png", "🌹 💐", "Roses for You", "roses for you bouquet proposal flowers", count=9, index=7,
                description="A boy on one knee giving a girl a bouquet of red roses"),
            png("Lovers/sheet-2.png", "💞 🫶", "Heart Above Us", "heart arms couple together", count=9, index=8,
                description="A couple seen from behind, making a heart with their arms"),
            png("Lovers/sheet-3.png", "🐰 🧸", "Bunny and Bear Love", "bunny bear love heart hug", count=9, index=0,
                description="A bunny and a bear hugging a pink heart"),
            png("Lovers/sheet-3.png", "💗 ♾️", "You Me & Forever", "you me and forever heart", count=9, index=1,
                label="You Me & Forever"),
            png("Lovers/sheet-3.png", "☕ 💕", "Together Always", "together always bear bunny tea", count=9, index=2,
                label="Together Always"),
            png("Lovers/sheet-3.png", "😴 🐰", "Sleepy Snuggle", "sleepy snuggle sleep good night bunny bear", count=9, index=3,
                description="A bunny and a bear sleeping under a pink blanket"),
            png("Lovers/sheet-3.png", "😘 💋", "Kiss Kiss", "kiss kiss bear bunny", count=9, index=4,
                label="Kiss Kiss"),
            png("Lovers/sheet-3.png", "😊 💗", "You Make My Heart Smile", "you make my heart smile", count=9, index=5,
                label="You make my heart smile"),
            png("Lovers/sheet-3.png", "🫖 💕", "My Person", "my person bear bunny cup", count=9, index=6,
                label="My Person"),
            png("Lovers/sheet-3.png", "🐰 ❤️", "I Love You", "i love you bunny bear hug", count=9, index=7,
                label="I Love You"),
            png("Lovers/sheet-3.png", "🧸 💖", "Hold My Heart", "hold my heart bear bunny", count=9, index=8,
                description="A bear and a bunny holding a big pink heart together"),
        ],
    },
    {
        "id": "littlemiss", "title": "Little Miss", "subtitle": "Sweet everyday chats",
        "tint": "#D0459B", "top": "#FFE0F0", "bottom": "#FFF5FA", "ink": ["#F06AAE", "#A8327D"],
        "tray": "Ribbon",
        # The card picture is the owner's "Little Miss" design, which is not a sticker itself.
        "banner_file": "LittleMiss/icon.png",
        # Every Little Miss sticker is free. These six lead the category, as before.
        "free": "all",
        "first": ["Hello", "Good Morning", "Good Night", "Thank You", "Love You", "Sending Hugs"],
        "stickers": [
            png("LittleMiss/sheet-1.png", "👋 😉", "Hello", "hello hi hey wave little miss girl", count=6, index=0,
                label="Hello"),
            png("LittleMiss/sheet-1.png", "🤔 💕", "How Are You", "how are you hru little miss girl", count=6, index=1,
                label="How Are You"),
            png("LittleMiss/sheet-1.png", "🙏 💖", "Thank You", "thank you thanks little miss girl", count=6, index=2,
                label="Thank You"),
            png("LittleMiss/sheet-1.png", "🤗 😘", "Sending Hugs", "sending hugs kiss little miss girl", count=6, index=3,
                label="Sending Hugs"),
            png("LittleMiss/sheet-1.png", "🎉 👑", "Congratulations", "congratulations congrats little miss girl", count=6, index=4,
                label="Congratulations"),
            png("LittleMiss/sheet-1.png", "🌙 😴", "Good Night", "good night sleep gn little miss girl", count=6, index=5,
                label="Good Night"),
            png("LittleMiss/sheet-2.png", "☀️ 😊", "Good Morning", "good morning gm sunshine little miss girl", count=6, index=0,
                label="Good Morning"),
            png("LittleMiss/sheet-2.png", "🙏 🥺", "Please", "please pray request little miss girl", count=6, index=1,
                label="Please"),
            png("LittleMiss/sheet-2.png", "😔 🌧️", "Sorry", "sorry apology sad little miss girl", count=6, index=2,
                label="Sorry"),
            png("LittleMiss/sheet-2.png", "💗 🤗", "Take Care", "take care love little miss girl", count=6, index=3,
                label="Take Care"),
            png("LittleMiss/sheet-2.png", "👋 🌈", "See You", "see you bye rainbow little miss girl", count=6, index=4,
                label="See You"),
            png("LittleMiss/sheet-2.png", "🥺 💕", "Miss You", "miss you little miss girl", count=6, index=5,
                label="Miss You"),
            png("LittleMiss/sheet-3.png", "👋 😉", "Bye", "bye goodbye wave little miss girl", count=6, index=0,
                label="Bye"),
            png("LittleMiss/sheet-3.png", "🤗 🎀", "Welcome", "welcome hello little miss girl", count=6, index=1,
                label="Welcome"),
            png("LittleMiss/sheet-3.png", "👌 😉", "No Problem", "no problem ok okay little miss girl", count=6, index=2,
                label="No Problem"),
            png("LittleMiss/sheet-3.png", "🫶 😊", "It's Okay", "its okay fine heart hands little miss girl", count=6, index=3,
                label="It's Okay"),
            png("LittleMiss/sheet-3.png", "❤️ 😊", "Love You", "love you little miss girl", count=6, index=4,
                label="Love You"),
            png("LittleMiss/sheet-3.png", "🤗 💗", "Hugs", "hugs hug little miss girl", count=6, index=5,
                label="Hugs"),
            png("LittleMiss/sheet-4.png", "📞 😊", "Call Me", "call me phone little miss girl", count=6, index=0,
                label="Call Me"),
            png("LittleMiss/sheet-4.png", "💬 📱", "Text Me", "text me message phone little miss girl", count=6, index=1,
                label="Text Me"),
            png("LittleMiss/sheet-4.png", "✋ ⌚", "Wait", "wait hold on little miss girl", count=6, index=2,
                label="Wait"),
            png("LittleMiss/sheet-4.png", "✅ 💪", "Done", "done finished complete little miss girl", count=6, index=3,
                label="Done"),
            png("LittleMiss/sheet-4.png", "👍 ✅", "Yes", "yes ok agree little miss girl", count=6, index=4,
                label="Yes"),
            png("LittleMiss/sheet-4.png", "❌ ✋", "No", "no nope little miss girl", count=6, index=5,
                label="No"),
            png("LittleMiss/sheet-5.png", "🤔", "Maybe", "maybe hmm thinking little miss girl", count=6, index=0,
                label="Maybe"),
            png("LittleMiss/sheet-5.png", "🙏 🌸", "God Bless You", "god bless you blessing pray little miss girl", count=6, index=1,
                label="God Bless You"),
            png("LittleMiss/sheet-5.png", "💪 🎒", "Let's Go", "lets go little miss girl", count=6, index=2,
                label="Let's Go"),
            png("LittleMiss/sheet-5.png", "⏰ 👋", "Talk Later", "talk later ttyl little miss girl", count=6, index=3,
                label="Talk Later"),
            png("LittleMiss/sheet-5.png", "💗 😊", "Don't Worry", "dont worry relax little miss girl", count=6, index=4,
                label="Don't Worry"),
            png("LittleMiss/sheet-5.png", "😒 💭", "Bored", "bored boring little miss girl", count=6, index=5,
                label="Bored"),
        ],
    },
    {
        "id": "pippoppy", "title": "Pip & Poppy", "subtitle": "Two little penguins in love",
        "tint": "#7B61D9", "top": "#E8E6FF", "bottom": "#FDF2FA", "ink": ["#9C8CF0", "#5B3FC0"],
        "tray": "Sparkling heart", "banner_sticker": 0,
        "free": "all",
        "stickers": [
            png("PipPoppy/sheet-1.png", "🐧 💕", "Pip & Poppy", "pip and poppy penguins hug love", count=6, index=0, solid=250,
                label="Pip & Poppy"),
            png("PipPoppy/sheet-1.png", "❤️ 🐧", "I Love You", "i love you heart penguins", count=6, index=1, solid=250,
                label="I Love You"),
            png("PipPoppy/sheet-1.png", "😘 💋", "Kisses", "kisses kiss penguins", count=6, index=2, solid=250,
                label="Kisses"),
            png("PipPoppy/sheet-1.png", "🤗 💕", "Hugs", "hugs hug penguins", count=6, index=3, solid=250,
                label="Hugs"),
            png("PipPoppy/sheet-1.png", "💌 🥺", "Miss You", "miss you letter penguins", count=6, index=4, solid=250,
                label="Miss You"),
            png("PipPoppy/sheet-1.png", "🫶 💗", "Heart Hands", "heart hands penguins love", count=6, index=5, solid=250,
                description="Pip and Poppy making a heart with their wings"),
            png("PipPoppy/sheet-2.png", "😊 💕", "You Make Me Happy", "you make me happy", count=4, index=0,
                label="You Make Me Happy"),
            png("PipPoppy/sheet-2.png", "🍀 💗", "Lucky to Have You", "lucky to have you clover", count=4, index=1,
                label="Lucky to Have You"),
            png("PipPoppy/sheet-2.png", "👑 💖", "My Favorite Person", "my favorite person heart", count=4, index=2,
                label="My Favorite Person"),
            png("PipPoppy/sheet-2.png", "💭 💗", "Thinking of You", "thinking of you", count=4, index=3,
                label="Thinking of You"),
            png("PipPoppy/sheet-3.png", "🤗 💕", "Never Let Go", "never let go hug", count=4, index=0,
                label="Never Let Go"),
            png("PipPoppy/sheet-3.png", "🏡 💗", "My Happy Place", "my happy place hug", count=4, index=1,
                label="My Happy Place"),
            png("PipPoppy/sheet-3.png", "🫂 💙", "I'm Here for You", "im here for you comfort hug", count=4, index=2,
                label="I'm Here for You"),
            png("PipPoppy/sheet-3.png", "💞 ♾️", "Made for Each Other", "made for each other", count=4, index=3,
                label="Made for Each Other"),
            png("PipPoppy/sheet-4.png", "🥺 🙏", "Sorry My Love", "sorry my love apology", count=4, index=0,
                label="Sorry, My Love!"),
            png("PipPoppy/sheet-4.png", "🤗 ❤️", "I Need You", "i need you hug", count=4, index=1,
                label="I Need You"),
            png("PipPoppy/sheet-4.png", "👋 📅", "See You Soon", "see you soon bye", count=4, index=2,
                label="See You Soon"),
            png("PipPoppy/sheet-4.png", "💗 🧣", "Take Care Love", "take care love", count=4, index=3,
                label="Take Care Love"),
            png("PipPoppy/sheet-5.png", "☀️ ☕", "Good Morning Love", "good morning love coffee", count=4, index=0,
                label="Good Morning, Love!"),
            png("PipPoppy/sheet-5.png", "🌙 😴", "Good Night Baby", "good night baby sleep", count=4, index=1,
                label="Good Night, Baby!"),
            png("PipPoppy/sheet-5.png", "😘 💕", "Love You More", "love you more kiss", count=4, index=2,
                label="Love You More"),
            png("PipPoppy/sheet-5.png", "💞 🎀", "Together Forever", "together forever hug", count=4, index=3,
                label="Together Forever"),
            png("PipPoppy/sheet-6.png", "😤 💨", "Hmph", "hmph sulking upset", count=5, index=0,
                label="Hmph!"),
            png("PipPoppy/sheet-6.png", "🙄 💬", "Don't Talk to Me", "dont talk to me upset angry", count=5, index=1,
                label="Don't Talk to Me!"),
            png("PipPoppy/sheet-6.png", "😠 💢", "I'm Mad at You", "im mad at you angry", count=5, index=2,
                label="I'm Mad at You!"),
            png("PipPoppy/sheet-6.png", "😾 ⚡", "Not Fair", "not fair angry", count=5, index=3,
                label="Not Fair!"),
            png("PipPoppy/sheet-6.png", "🤗 💕", "Still Love You", "still love you hug make up", count=5, index=4,
                label="Still Love You!"),
        ],
    },
    {
        "id": "poppy", "title": "Poppy", "subtitle": "A little penguin for every chat",
        "tint": "#8E5CC9", "top": "#EFE4FB", "bottom": "#FAF5FF", "ink": ["#B58BE6", "#6E3FB0"],
        "tray": "Penguin", "banner_sticker": 1,
        "free": ["Welcome", "Hello", "I Love You", "Good Morning", "Thank You", "I Miss You"],
        "stickers": [
            png("Poppy/01-thank-you.png", "🙏 💜", "Thank You", "thank you thanks penguin",
                label="Thank You!"),
            png("Poppy/sheet-1.png", "👋 💜", "Welcome", "welcome hi penguin", count=6, index=0,
                label="Welcome"),
            png("Poppy/sheet-1.png", "❤️ 🐧", "I Love You", "i love you heart penguin", count=6, index=1,
                label="I Love You"),
            png("Poppy/sheet-1.png", "☀️ ☕", "Good Morning", "good morning sun coffee penguin", count=6, index=2,
                label="Good Morning"),
            png("Poppy/sheet-1.png", "👋 😉", "Bye Bye", "bye bye goodbye wave penguin", count=6, index=3,
                label="Bye Bye"),
            png("Poppy/sheet-1.png", "🥺 💗", "I Miss You", "i miss you sad tissue penguin", count=6, index=4,
                label="I Miss You"),
            png("Poppy/sheet-1.png", "🤒 🌡️", "I Am Sick", "i am sick ill fever penguin", count=6, index=5,
                label="I am Sick"),
            png("Poppy/sheet-2.png", "😄 💕", "Happy", "happy joy penguin", count=6, index=0,
                label="Happy"),
            png("Poppy/sheet-2.png", "👋 😊", "Hello", "hello hi wave penguin", count=6, index=1,
                label="Hello"),
            png("Poppy/sheet-2.png", "👍 ✅", "Yes", "yes ok thumbs up penguin", count=6, index=2,
                label="Yes"),
            png("Poppy/sheet-2.png", "🙅 ❌", "No", "no nope penguin", count=6, index=3,
                label="No"),
            png("Poppy/sheet-2.png", "🙏 💗", "Grateful", "grateful thankful heart penguin", count=6, index=4,
                label="Grateful"),
            png("Poppy/sheet-2.png", "😴 🌙", "Sweet Dreams", "sweet dreams good night sleep penguin", count=6, index=5,
                label="Sweet Dreams"),
            png("Poppy/sheet-3.png", "😮 ✨", "Wow", "wow amazing surprised penguin", count=6, index=0, solid=250,
                label="Wow!"),
            png("Poppy/sheet-3.png", "🥺 🙏", "Please", "please pretty please penguin", count=6, index=1, solid=250,
                label="Please"),
            png("Poppy/sheet-3.png", "💪 ⭐", "I Can Do This", "i can do this strong hero penguin", count=6, index=2, solid=250,
                label="I Can Do This!"),
            png("Poppy/sheet-3.png", "🏆 👍", "Great Work", "great work well done trophy penguin", count=6, index=3, solid=250,
                label="Great Work!"),
            png("Poppy/sheet-3.png", "🤫 😉", "Shhh", "shh quiet secret penguin", count=6, index=4, solid=250,
                label="Shhhhhh..."),
            png("Poppy/sheet-3.png", "😢 💗", "Sorry", "sorry apology heart penguin", count=6, index=5, solid=250,
                label="Sorry"),
        ],
    },
    {
        "id": "pip", "title": "Pip", "subtitle": "A happy blue penguin for every chat",
        "tint": "#2F80ED", "top": "#E1F0FF", "bottom": "#F4FAFF", "ink": ["#5AA0F2", "#1C5FC2"],
        "tray": "Blue heart", "banner_sticker": 0,
        "free": ["Pip", "Welcome", "Hello", "I Love You", "Good Morning", "I Miss You"],
        "stickers": [
            png("Pip/01-pip.jpg", "🐧 💙", "Pip", "pip penguin hello cool",
                label="Pip"),
            png("Pip/sheet-1.png", "👋 💙", "Welcome", "welcome hi penguin", count=6, index=0,
                label="Welcome"),
            png("Pip/sheet-1.png", "❤️ 🐧", "I Love You", "i love you heart penguin", count=6, index=1,
                label="I Love You"),
            png("Pip/sheet-1.png", "☀️ ☕", "Good Morning", "good morning sun coffee penguin", count=6, index=2,
                label="Good Morning"),
            png("Pip/sheet-1.png", "👋 😉", "Bye Bye", "bye bye goodbye wave penguin", count=6, index=3,
                label="Bye Bye"),
            png("Pip/sheet-1.png", "🥺 ❤️", "I Miss You", "i miss you sad tissue penguin", count=6, index=4,
                label="I Miss You"),
            png("Pip/sheet-1.png", "🤒 🌡️", "I Am Sick", "i am sick ill fever penguin", count=6, index=5,
                label="I am Sick"),
            png("Pip/sheet-2.png", "😄 💕", "Happy", "happy joy penguin", count=6, index=0,
                label="Happy"),
            png("Pip/sheet-2.png", "👋 😊", "Hello", "hello hi wave penguin", count=6, index=1,
                label="Hello"),
            png("Pip/sheet-2.png", "👍 ✅", "Yes", "yes ok thumbs up penguin", count=6, index=2,
                label="Yes"),
            png("Pip/sheet-2.png", "🙅 ❌", "No", "no nope penguin", count=6, index=3,
                label="No"),
            png("Pip/sheet-2.png", "🙏 💗", "Grateful", "grateful thankful heart penguin", count=6, index=4,
                label="Grateful"),
            png("Pip/sheet-2.png", "😴 🌙", "Sweet Dreams", "sweet dreams good night sleep penguin", count=6, index=5,
                label="Sweet Dreams"),
            png("Pip/sheet-3.png", "😮 ✨", "Wow", "wow amazing surprised penguin", count=6, index=0, solid=250,
                label="Wow!"),
            png("Pip/sheet-3.png", "🥺 🙏", "Please", "please pretty please penguin", count=6, index=1, solid=250,
                label="Please"),
            png("Pip/sheet-3.png", "💪 ⭐", "I Can Do This", "i can do this strong hero penguin", count=6, index=2, solid=250,
                label="I Can Do This!"),
            png("Pip/sheet-3.png", "🏆 👍", "Great Work", "great work well done trophy penguin", count=6, index=3, solid=250,
                label="Great Work!"),
            png("Pip/sheet-3.png", "🤫 😉", "Shhh", "shh quiet secret penguin", count=6, index=4, solid=250,
                label="Shhhhhh..."),
            png("Pip/sheet-3.png", "😢 ❤️", "Sorry", "sorry apology heart penguin", count=6, index=5, solid=250,
                label="Sorry"),
        ],
    },
    {
        "id": "couples", "title": "Couples", "subtitle": "Just the two of us",
        "tint": "#B5527A", "top": "#F8E1EA", "bottom": "#FDF3F6", "ink": ["#D67C9F", "#9E3E65"],
        "tray": "Two hearts", "banner_sticker": 0,
        "free": ["Couple Hug", "Love You", "Couple Kiss", "Forever and Always", "Love You to the Moon and Back", "Better Together Heart"],
        "stickers": [
            png("Couples/sheet-1.png", "💑 💕", "Couple Hug", "couple hug love together", count=8, index=0,
                description="A couple sitting close, seen from behind, with hearts around them"),
            png("Couples/sheet-1.png", "💍 💕", "Happy Anniversary to Us", "happy anniversary to us couple", count=8, index=1,
                label="happy Anniversary to us"),
            png("Couples/sheet-1.png", "🌷 💝", "Tulips for You", "tulips flowers for you bouquet gift", count=8, index=2,
                description="A bouquet of pink tulips wrapped in paper with a bow and a for you tag"),
            png("Couples/sheet-1.png", "💞 ♾️", "Forever and Always", "forever and always love", count=8, index=3,
                label="forever and always"),
            png("Couples/sheet-1.png", "💌 ❤️", "Love You More Everyday", "love you more everyday letter stamp", count=8, index=5,
                label="LOVE YOU MORE EVERYDAY"),
            png("Couples/sheet-1.png", "📅 💕", "365 Days Endless Love", "365 days countless memories endless love anniversary", count=8, index=6,
                label="365 days countless memories endless love"),
            png("Couples/sheet-1.png", "🥰 💗", "Thank You for Being My Person", "thank you for being my person love", count=8, index=7,
                label="thank you for being my person"),
            png("Couples/sheet-2.png", "💏 📸", "You + Me Photo", "you and me photo polaroid kiss couple", count=4, index=0,
                label="you + me"),
            png("Couples/sheet-2.png", "☕ 💕", "Better Together Mugs", "better together always us coffee mugs", count=4, index=1,
                label="Better Together, Always Us"),
            png("Couples/sheet-3.png", "📅 💕", "Every Day with You Is Special", "every day with you is special", count=13, index=0,
                label="Every day with you is special"),
            png("Couples/sheet-3.png", "💏 💕", "Couple Kiss", "couple kiss kissing love", count=13, index=1,
                description="A couple kissing, with hearts and a bow"),
            png("Couples/sheet-3.png", "💗 🎀", "Better Together Heart", "better together heart", count=13, index=2,
                label="better together"),
            png("Couples/sheet-3.png", "🌍 💕", "Us Against the World", "its us against the world", count=13, index=3,
                label="It's us against the world"),
            png("Couples/sheet-3.png", "🙏 💗", "So Grateful for You", "so grateful for you thankful", count=13, index=4,
                label="so grateful for you"),
            png("Couples/sheet-3.png", "🏡 💕", "Together Is My Favorite Place", "together is my favorite place to be", count=13, index=5,
                label="together is my favorite place to be"),
            png("Couples/sheet-3.png", "🤞 💗", "Pinky Promise", "pinky promise hands", count=13, index=6,
                description="Two hands holding a pinky promise, with hearts"),
            png("Couples/sheet-3.png", "💞 ♾️", "Today Tomorrow Always Forever", "you are my today tomorrow always forever", count=13, index=7,
                label="you are my: today, tomorrow, always, forever"),
            png("Couples/sheet-3.png", "📖 💕", "Some Love Stories Never End", "some love stories never end", count=13, index=8,
                label="Some love stories never end"),
            png("Couples/sheet-3.png", "🖼️ 💕", "You + Me Photos", "you and me photos string hearts", count=13, index=9,
                label="you + me"),
            png("Couples/sheet-3.png", "🧸 ❤️", "Teddy I Love You", "teddy bear i love you", count=13, index=10,
                label="i love you"),
            png("Couples/sheet-3.png", "🌙 💗", "Love You to the Moon and Back", "love you to the moon and back", count=13, index=11,
                label="love you to the moon and back"),
            png("Couples/sheet-3.png", "🫙 💕", "All of Me Loves All of You", "all of me loves all of you jar lights", count=13, index=12,
                label="all of me loves all of you"),
            png("Lovers/sheet-1.png", "🥰 ❤️", "Love You", "love you couple hug", count=15, index=0,
                label="Love You"),
            png("Lovers/sheet-1.png", "😘 🤗", "Hugs & Kisses", "hugs and kisses couple", count=15, index=3,
                label="Hugs & Kisses"),
            png("Lovers/sheet-1.png", "☕ 💕", "Together", "together couple blanket coffee", count=15, index=6,
                label="Together"),
            png("Lovers/sheet-1.png", "🧸 💗", "My Favorite", "my favorite teddy bear hug", count=15, index=4,
                label="My Favorite"),
            png("Lovers/sheet-1.png", "💗 🤗", "My Heart", "my heart hug", count=15, index=9,
                label="My Heart"),
            png("Lovers/sheet-1.png", "🤳 💕", "Memories", "memories selfie couple", count=15, index=10,
                label="Memories"),
            png("Lovers/sheet-1.png", "🥤 💑", "We Are a Team", "we are a team milkshake couple", count=15, index=13,
                label="We Are a Team"),
        ],
    },
    {
        "id": "family", "title": "Family", "subtitle": "Home is where the heart is",
        "tint": "#4C97E8", "top": "#E0EEFF", "bottom": "#F2F8FF", "ink": ["#7CB8FF", "#3D7FE0"],
        "tray": "House with garden",
        "free": ["Family Hug", "I Love My Family", "Love You Mom", "Love You Dad", "We Are Family", "Home Sweet Home"],
        "stickers": [
            png("Family/sheet-1.png", "👩 ❤️", "Love You Mom", "love you mom mother mum", label="Love you Mom", index=0),
            png("Family/sheet-1.png", "👨‍👩‍👧 ❤️", "Family", "family love heart", label="Family", index=1),
            png("Family/sheet-1.png", "👨 💙", "Love You Dad", "love you dad father", label="Love you Dad", index=2),
            png("Family/sheet-1.png", "👨‍👩‍👧 🤗", "Family Hug", "family hug mom dad",
                description="Mom, dad and their little girl hugging with smiles and hearts", index=3),
            png("Family/sheet-1.png", "🏡 💕", "Home Sweet Home", "home sweet home house",
                label="Home Sweet Home", index=4),
            png("Family/sheet-2.png", "📸 💕", "Memories With Family", "memories family quote", count=8, index=0,
                label="The best thing about memories is making them with family"),
            png("Family/sheet-2.png", "❤️ 👨‍👩‍👧", "I Love My Family", "i love my family", count=8, index=1,
                label="I love my Family"),
            png("Family/sheet-2.png", "😊 👨‍👩‍👧‍👦", "One Big Happy Family", "one big happy family", count=8, index=2,
                label="One Big happy Family"),
            png("Family/sheet-2.png", "💞 👨‍👩‍👧", "We Are Family", "we are family", count=8, index=3,
                label="We are Family"),
            png("Family/sheet-2.png", "📸 😁", "Say Cheese", "say cheese photo camera", count=8, index=4,
                label="Say Cheese!"),
            png("Family/sheet-2.png", "📷 🌼", "Camera", "camera photo flowers", count=8, index=5,
                description="A light blue camera surrounded by white daisies and a pink heart"),
            png("Family/sheet-2.png", "💖 👨‍👩‍👧", "Family Is Everything", "family is everything", count=8, index=6,
                label="Family is Everything"),
            png("Family/sheet-2.png", "🌸 💕", "Every Family Is Beautiful", "every family is beautiful favorite quote",
                count=8, index=7, label="Every family is beautiful but ours is my favorite"),
            png("Family/sheet-3.png", "🏡 💕", "No Place Like Home", "there is no place like home house",
                count=5, index=0, label="There is no place like home"),
            png("Family/sheet-3.png", "💗 🎀", "Family Is Forever", "family is forever heart", count=5, index=1,
                label="Family is Forever"),
            png("Family/sheet-3.png", "☀️ 🎈", "Plays Together Stays Together", "family plays together stays together",
                count=5, index=2, label="A Family that plays together stays together"),
            png("Family/sheet-3.png", "🧵 💗", "Work of the Heart", "families are a work of the heart",
                count=5, index=3, label="Families are a work of the Heart"),
            png("Family/sheet-3.png", "🌳 💕", "Starts and Ends With Family", "it all starts and ends with family tree",
                count=5, index=4, label="It all starts and ends with Family"),
            png("Family/sheet-4.png", "👨‍👩‍👦 🤗", "Family Hug With Son", "family hug mom dad son baby boy", count=3, index=0,
                description="Mom and dad hugging their little son, all smiling, with pink hearts"),
            png("Family/sheet-4.png", "💑 💕", "Mom and Dad", "mom dad couple parents hug love", count=3, index=1,
                description="Mom and dad hugging and smiling with pink hearts and sparkles"),
            png("Family/sheet-4.png", "👨‍👩‍👧‍👦 💕", "Family of Four", "family of four hug mom dad son daughter", count=3, index=2,
                description="Mom and dad hugging their son and daughter, everyone laughing, with hearts"),
        ],
    },
    {
        "id": "birthday", "title": "Birthday", "subtitle": "Make every birthday sparkle",
        "tint": "#F08A24", "top": "#FFF0D9", "bottom": "#FFF8EE", "ink": ["#FFB45C", "#E8781A"],
        "tray": "Birthday cake", "banner_sticker": 2,
        "free": ["Happy Birthday", "Make a Wish", "Happy Birthday to You", "It's Your Day", "Cheers to You", "Let's Celebrate"],
        "stickers": [
            png("Birthday/sheet-1.png", "🎂 🎉", "Happy Birthday", "happy birthday hbd", count=9, index=0,
                label="Happy Birthday!"),
            png("Birthday/sheet-1.png", "🎈 🎉", "It's Your Day", "it's your day birthday balloons", count=9, index=1,
                label="It's your DAY!"),
            png("Birthday/sheet-1.png", "🎂 🕯️", "Make a Wish", "make a wish cake candles birthday", count=9, index=2,
                label="Make a wish"),
            png("Birthday/sheet-1.png", "👑 🎉", "Birthday Vibes", "birthday vibes crown", count=9, index=3,
                label="Birthday VIBES"),
            png("Birthday/sheet-1.png", "🥳 ✨", "Another Year of Awesome", "another year of awesome birthday", count=9, index=4,
                label="Another year of Awesome!"),
            png("Birthday/sheet-1.png", "🥂 💖", "Cheers to You", "cheers to you champagne celebrate", count=9, index=5,
                label="Cheers to you!"),
            png("Birthday/sheet-1.png", "🎁 🎉", "Happy Birthday to You", "happy birthday to you gift present", count=9, index=6,
                label="Happy Birthday to YOU!"),
            png("Birthday/sheet-1.png", "💖 🎂", "Birthday Love", "birthday love heart", count=9, index=7,
                label="Birthday Love"),
            png("Birthday/sheet-1.png", "🥳 🎊", "Let's Celebrate", "let's celebrate party hat", count=9, index=8,
                label="Let's Celebrate!"),
            png("Birthday/sheet-2.png", "👑 🎂", "Happy Birthday Crown", "happy birthday crown hbd", count=12, index=0,
                label="Happy Birthday!"),
            png("Birthday/sheet-2.png", "🎈 💌", "Birthday Wishes", "birthday wishes balloons", count=12, index=1,
                label="Birthday Wishes"),
            png("Birthday/sheet-2.png", "💭 🌸", "Thinking of You", "thinking of you flowers", count=12, index=2,
                label="Thinking of You"),
            png("Birthday/sheet-2.png", "🌈 ☀️", "Have a Lovely Day", "have a lovely day rainbow sun", count=12, index=3,
                label="Have a Lovely Day!"),
            png("Birthday/sheet-2.png", "🎂 🌸", "Wonderful Birthday", "wishing you a wonderful birthday cake", count=12, index=4,
                label="Wishing You a Wonderful Birthday!"),
            png("Birthday/sheet-2.png", "🎁 💜", "Just for You", "just for you gifts presents", count=12, index=5,
                label="Just for You"),
            png("Birthday/sheet-2.png", "🌷 🎀", "Take Care", "take care and enjoy your special day", count=12, index=6,
                label="Take Care and Enjoy Your Special Day!"),
            png("Birthday/sheet-2.png", "🧸 💌", "Sending Warm Wishes", "sending warm wishes teddy bear", count=12, index=7,
                label="Sending Warm Wishes"),
            png("Birthday/sheet-2.png", "💖 🎀", "You Are Very Special", "you are very special", count=12, index=8,
                label="You are Very Special"),
            png("Birthday/sheet-2.png", "😊 🌸", "Beautiful Moments", "may your birthday be filled with smiles comfort beautiful moments", count=12, index=9,
                label="May your Birthday be filled with Smiles, Comfort & Beautiful Moments"),
            png("Birthday/sheet-2.png", "💜 🌿", "Enjoy the Little Things", "enjoy the little things lavender", count=12, index=10,
                label="Enjoy the little Things"),
            png("Birthday/sheet-2.png", "🎉 🥳", "Celebrating You Today", "celebrating you today party", count=12, index=11,
                label="Celebrating YOU Today!"),
        ],
    },
    {
        "id": "sisters", "title": "Sisters", "subtitle": "Sister love, forever",
        "tint": "#F2805E", "top": "#FFE7DA", "bottom": "#FFF5EE", "ink": ["#FFA07A", "#EE5D7A"],
        "tray": "Crown",
        "free": ["Sisters Forever", "Love You My Sisi", "My Best Sis Heart", "Best Sis in the World", "Sister Love Heart", "Sisters Are Forever Friends"],
        "stickers": [
            png("Sisters/01-love-you-my-sisi.png", "💖 👭", "Love You My Sisi", "love you my sisi sis sister hug",
                label="Love you my Sisi"),
            grid(SIS_A, SIS_A_ROWS, 0, "💕 🤗", "Love You Sis Cuddle", "love you sis sister cuddle hug",
                 label="I Love You Sis"),
            grid(SIS_A, SIS_A_ROWS, 1, "💗 👭", "My Best Sis Heart", "my best sis sister heart", label="My Best Sis"),
            grid(SIS_A, SIS_A_ROWS, 3, "😘 👭", "Just Sisters Kiss", "just sisters kiss", label="Just Sisters"),
            grid(SIS_A, SIS_A_ROWS, 4, "💞 👭", "Sisters Forever", "sisters forever", label="Sisters Forever"),
            grid(SIS_A, SIS_A_ROWS, 5, "🎀 👭", "Sisterhood Forever", "sisterhood forever sisters",
                 label="Sisterhood forever"),
            grid(SIS_A, SIS_A_ROWS, 6, "🥳 👭", "You're My Sis", "you're my sis sister happy", label="You're My Sis"),
            grid(SIS_A, SIS_A_ROWS, 7, "🤳 👭", "Besties Sisters", "besties sisters selfie", label="Besties Sisters"),
            grid(SIS_A, SIS_A_ROWS, 8, "👑 💖", "Sister Love Heart", "sister love heart crown", label="Sister Love"),
            grid(SIS_A, SIS_A_ROWS, 9, "🐰 🤗", "Always Together Sis", "always together sisters bunny",
                 label="Always Together"),
            grid(SIS_B, SIS_B_ROWS, 1, "💕 👭", "My Best Sis", "my best sis sister", label="My Best Sis"),
            grid(SIS_B, SIS_B_ROWS, 2, "👑 💜", "Best Sis in the World", "best sis in the world crown",
                 label="Best Sis in the World"),
            grid(SIS_B, SIS_B_ROWS, 3, "🤗 👭", "Just Sisters", "just sisters hug", label="Just Sisters"),
            grid(SIS_B, SIS_B_ROWS, 4, "😘 💕", "Sisters Forever Kiss", "sisters forever kiss", label="Sisters Forever"),
            grid(SIS_B, SIS_B_ROWS, 5, "😎 ✌️", "Sisters by Heart", "sisters by heart sunglasses",
                 label="Sisters by heart"),
            grid(SIS_B, SIS_B_ROWS, 7, "☕ 👭", "Better Together", "better together sisters cocoa",
                 label="Better Together"),
            grid(SIS_B, SIS_B_ROWS, 8, "👑 💖", "You're My Sister", "you're my sister heart crown",
                 label="You're My Sister"),
            grid(SIS_B, SIS_B_ROWS, 9, "🐰 💕", "Sisters Make Life Sweeter", "sisters make life sweeter bunny",
                 label="Sisters Make Life Sweeter"),
            png("Sisters/02-partners-in-crime.png", "😎 💕", "Partners in Crime", "partners in crime sisters fun",
                label="Partners in Crime"),
            png("Sisters/03-love-you-forever-and-ever.png", "💖 💜", "Love You Forever and Ever",
                "love you forever and ever sister", label="Love you Forever and Ever"),
            png("Sisters/04-sisters-are-forever-friends.png", "👭 💕", "Sisters Are Forever Friends",
                "sisters are forever friends", label="Sisters are Forever Friends"),
        ],
    },
    {
        "id": "friendship", "title": "Friendship", "subtitle": "For your besties",
        "tint": "#A16AE8", "top": "#EEE2FF", "bottom": "#F8F3FF", "ink": ["#C084FC", "#8B3FD9"],
        "tray": "Hugging face",
        "free": ["Best Friend", "Friends Forever", "Besties", "BFF Forever", "Love You Bestie", "Happy Friendship Day"],
        "stickers": [
            png("Friendship/01-bff-girls.png", "👭 💖", "BFF Girls", "bff best friends girls wink", label="BFF"),
            png("Friendship/02-friends-forever.png", "🤗 👭", "Friends Forever", "friends forever hug girls",
                label="Friends Forever"),
            png("Friendship/03-soul-sisters.png", "👭 🌙", "Soul Sisters", "soul sisters moon girls",
                label="Soul Sisters"),
            png("Friendship/04-besties.png", "🤳 👭", "Besties", "besties selfie girls", label="Besties"),
            png("Friendship/05-best-friends-puppies.png", "🐶 💕", "Best Friends Puppies", "best friends puppies dogs",
                label="Best Friends"),
            png("Friendship/06-bff-bear-and-bunny.png", "🧸 🐰", "BFF Bear and Bunny", "bff bear bunny crown",
                label="BFF"),
            png("Friendship/07-happy-friendship-day.png", "🎉 👭", "Happy Friendship Day", "happy friendship day party",
                label="Happy Friendship Day"),
            png("Friendship/08-i-cherish-you.png", "💐 🤗", "I Cherish You", "i cherish you flowers hug",
                label="I Cherish You"),
            png("Friendship/09-sweet-bunnies.png", "🐰 🍦", "Sweet Bunnies", "sweet bunnies ice cream",
                label="Sweet"),
            png("Friendship/10-bestie-squad.png", "👯 ✌️", "Bestie Squad", "bestie squad girls group",
                label="Bestie Squad"),
            png("Friendship/11-love-you-girls.png", "💕 👭", "Love You Bestie", "love you bestie girls",
                label="Love You"),
            png("Friendship/12-sweet-bestie.png", "💖 🎀", "Sweet Bestie", "sweet bestie text", label="Sweet Bestie"),
            png("Friendship/13-friendship-goals.png", "👑 💕", "Friendship Goals", "friendship goals crown text",
                label="Friendship Goals"),
            png("Friendship/14-always-together.png", "💞 ✨", "Always Together", "always together text",
                label="Always Together"),
            png("Friendship/15-bestie-love.png", "💗 🎀", "Bestie Love", "bestie love text", label="Bestie Love"),
            png("Friendship/16-best-friend.png", "💕 🌸", "Best Friend", "best friend text", label="Best Friend"),
            png("Friendship/17-bff-forever.png", "💖 ⭐", "BFF Forever", "bff forever text", label="BFF Forever"),
            png("Friendship/18-soul-sisters-lettering.png", "💜 🌼", "Soul Sisters Lettering", "soul sisters text",
                label="Soul Sisters"),
            png("Friendship/19-bestie-vibes.png", "🎀 ✨", "Bestie Vibes", "bestie vibes text", label="Bestie Vibes"),
            png("Friendship/20-forever-besties.png", "💕 🎀", "Forever Besties", "forever besties text",
                label="Forever Besties"),
            png("Friendship/21-my-girl.png", "💖 🌸", "My Girl", "my girl text", label="My Girl"),
        ],
    },
    {
        "id": "wishes", "title": "Celebrations", "subtitle": "For every special day",
        "tint": "#D9485F", "top": "#FDE3E7", "bottom": "#FFF4F5", "ink": ["#F27A8C", "#C2364D"],
        "tray": "Wrapped gift", "banner_sticker": 8,
        "free": ["Happy New Year", "Merry Christmas", "Happy Diwali", "Happy Valentine's Day", "Happy Mother's Day", "Happy Anniversary"],
        "stickers": [
            png("Wishes/sheet-1.png", "👩 💐", "Happy Mother's Day", "happy mother's day mom mothers day", count=2, index=0,
                label="Happy Mother's Day"),
            png("Wishes/sheet-1.png", "👨 👑", "Happy Father's Day", "happy father's day dad fathers day", count=2, index=1,
                label="Happy Father's Day"),
            png("Wishes/sheet-2.png", "👩‍👧 💐", "Mother's Day Hug", "happy mother's day mom daughter hug", count=13, index=0,
                label="Happy Mother's Day!"),
            png("Wishes/sheet-2.png", "👨‍👦 👑", "Father's Day Hug", "happy father's day dad son hug", count=13, index=1,
                label="Happy Father's Day!"),
            png("Wishes/sheet-2.png", "💝 🌹", "Happy Valentine's Day", "happy valentine's day valentine love", count=13, index=2,
                label="Happy Valentine's Day!"),
            png("Wishes/sheet-2.png", "🍎 📚", "Happy Teacher's Day", "happy teacher's day teacher", count=13, index=3,
                label="Happy Teacher's Day!"),
            png("Wishes/sheet-2.png", "👩 🌸", "Happy Women's Day", "happy women's day women", count=13, index=4,
                label="Happy Women's Day!"),
            png("Wishes/sheet-2.png", "🧒 🎈", "Happy Children's Day", "happy children's day kids", count=13, index=5,
                label="Happy Children's Day!"),
            png("Wishes/sheet-2.png", "🎆 ✨", "Happy New Year", "happy new year fireworks", count=13, index=6,
                label="Happy New Year!"),
            png("Wishes/sheet-2.png", "🎄 🎅", "Merry Christmas", "merry christmas santa xmas", count=13, index=7,
                label="Merry Christmas!"),
            png("Wishes/sheet-2.png", "🐰 🥚", "Happy Easter", "happy easter bunny eggs", count=13, index=8,
                label="Happy Easter!"),
            png("Wishes/sheet-2.png", "🪔 ✨", "Happy Diwali", "happy diwali deepavali diya", count=13, index=9,
                label="Happy Diwali!"),
            png("Wishes/sheet-2.png", "🍚 🌾", "Happy Pongal", "happy pongal harvest", count=13, index=10,
                label="Happy Pongal!"),
            png("Wishes/sheet-2.png", "🌙 🕌", "Eid Mubarak", "eid mubarak eid", count=13, index=11,
                label="Eid Mubarak!"),
            png("Wishes/sheet-2.png", "🌴 🌼", "Happy Onam", "happy onam kerala", count=13, index=12,
                label="Happy Onam!"),
            png("Wishes/sheet-3.png", "🎂 🐱", "Happy Birthday Girl", "happy birthday cake girl", count=6, index=0,
                label="Happy Birthday!"),
            png("Wishes/sheet-3.png", "💕 🎀", "Happy Anniversary", "happy anniversary love", count=6, index=1,
                label="Happy Anniversary!"),
            png("Wishes/sheet-3.png", "💍 🕊️", "Happy Wedding Day", "happy wedding day rings marriage", count=6, index=2,
                label="Happy Wedding Day!"),
            png("Wishes/sheet-3.png", "💍 💜", "Happy Engagement", "happy engagement ring", count=6, index=3,
                label="Happy Engagement!"),
            png("Wishes/sheet-3.png", "👭 💕", "Happy Friendship Day", "happy friendship day friends", count=6, index=5,
                label="Happy Friendship Day!"),
            png("GoodWishes/sheet-2.png", "🎄 🔔", "Happy Christmas", "happy christmas merry xmas", count=4, index=2,
                label="Happy Christmas!"),
            png("GoodWishes/sheet-2.png", "🎂 🎈", "Happy Birthday Balloons", "happy birthday balloons cake", count=4, index=3,
                label="Happy Birthday!"),
            png("GoodWishes/sheet-1.png", "👭 💕", "Happy Friendship Day Wish", "happy friendship day friends", count=6, index=0,
                label="Happy Friendship Day!"),
            png("GoodWishes/sheet-1.png", "🦃 🍂", "Happy Thanksgiving", "happy thanksgiving pumpkin autumn", count=6, index=1,
                label="Happy Thanksgiving!"),
            png("Wishes/sheet-3.png", "🎓 🌻", "Happy Graduation", "happy graduation graduate", count=6, index=4,
                label="Happy Graduation!"),
        ],
    },
    {
        "id": "goodwishes", "title": "Wishes", "subtitle": "Kind words for every moment",
        "tint": "#6C7BE0", "top": "#E6E9FD", "bottom": "#F5F6FF", "ink": ["#93A0F0", "#5563D0"],
        "tray": "Love letter", "banner_sticker": 0,
        "free": ["Congratulations", "Thank You So Much", "Get Well Soon", "All the Best", "Best Wishes", "So Proud of You"],
        "stickers": [
            png("GoodWishes/sheet-1.png", "🎉 ⭐", "Congratulations", "congratulations congrats well done", count=6, index=2,
                label="Congratulations!"),
            png("GoodWishes/sheet-1.png", "🙏 💐", "Thank You So Much", "thank you so much thanks", count=6, index=3,
                label="Thank You So Much!"),
            png("GoodWishes/sheet-1.png", "🤒 🧸", "Get Well Soon", "get well soon sick feel better", count=6, index=4,
                label="Get Well Soon!"),
            png("GoodWishes/sheet-1.png", "💌 🥺", "We Will Miss You", "we will miss you farewell goodbye", count=6, index=5,
                label="We Will Miss You!"),
            png("GoodWishes/congrats-trophy.png", "🏆 🎁", "Congrats Trophy", "congrats congratulations trophy gift win",
                label="Congrats!"),
            png("GoodWishes/sheet-2.png", "👑 🎉", "Congrats", "congrats congratulations crown", count=4, index=1,
                label="Congrats!"),
            png("GoodWishes/sheet-3.png", "⭐ 🌈", "All the Best", "all the best good luck", count=6, index=0,
                label="All the Best!"),
            png("GoodWishes/sheet-3.png", "🏆 🎉", "You Did It Trophy", "you did it trophy win", count=6, index=1,
                label="You Did It!"),
            png("GoodWishes/sheet-3.png", "💐 🎀", "Best Wishes", "best wishes", count=6, index=2,
                label="Best Wishes!"),
            png("GoodWishes/sheet-3.png", "⭐ 🎉", "Way to Go", "way to go well done", count=6, index=3,
                label="Way to Go!"),
            png("GoodWishes/sheet-3.png", "👑 👏", "Bravo", "bravo well done crown", count=6, index=4,
                label="Bravo!"),
            png("GoodWishes/sheet-3.png", "💖 🌸", "So Proud of You", "so proud of you proud", count=6, index=5,
                label="So Proud of You!"),
        ],
    },
    {
        "id": "feelings", "title": "Emotions", "subtitle": "Say how you feel",
        "tint": "#34B57E", "top": "#E0F7EA", "bottom": "#F3FCF6", "ink": ["#5AD39A", "#22A06B"],
        "tray": "Smiling face with smiling eyes",
        "free": ["Happy Star", "Laughing Star", "Love Struck Star", "Crying Star", "Angry Star", "I Love You"],
        "stickers": [
            png("Emotions/sheet-1.png", "😉 💕", "Winking Star", "wink happy star cute", count=10, index=0,
                description="A pink star with a bow winking happily among hearts"),
            png("Emotions/sheet-1.png", "😊 ⭐", "Happy Star", "happy smile joy star", count=10, index=1,
                description="A yellow star smiling with closed happy eyes"),
            png("Emotions/sheet-1.png", "😢 💧", "Crying Star", "sad cry tears star", count=10, index=2,
                description="A blue star crying with big teary eyes"),
            png("Emotions/sheet-1.png", "😠 💢", "Angry Star", "angry mad grumpy star", count=10, index=3,
                description="A purple star frowning with an angry mark"),
            png("Emotions/sheet-1.png", "😴 💤", "Sleepy Star", "sleepy sleep tired night star", count=10, index=4,
                description="A green star asleep in a striped night cap"),
            png("Emotions/sheet-1.png", "😜 ✨", "Playful Star", "playful wink fun star", count=10, index=5,
                description="An orange star winking playfully with little stars"),
            png("Emotions/sheet-1.png", "😍 💕", "Love Struck Star", "love heart eyes crush star", count=10, index=6,
                description="A pink star with heart eyes surrounded by hearts"),
            png("Emotions/sheet-1.png", "😮 ⭐", "Surprised Star", "surprised shocked wow star", count=10, index=7,
                description="A purple star with wide surprised eyes"),
            png("Emotions/sheet-1.png", "😂 💦", "Laughing Star", "laughing lol haha funny star", count=10, index=8,
                description="A blue star laughing so hard it cries"),
            png("Emotions/sheet-1.png", "💔 😢", "Heartbroken Star", "heartbroken sad broken heart star", count=10,
                index=9, description="A yellow star crying next to a broken heart"),
            png("Emotions/sheet-2.png", "❤️ 😊", "I Love You", "i love you love", count=6, index=0, label="I Love You"),
            png("Emotions/sheet-2.png", "🥺 💭", "I Miss You", "i miss you miss", count=6, index=1, label="I Miss You"),
            png("Emotions/sheet-2.png", "🙏 💐", "Thank You", "thank you thanks", count=6, index=2, label="Thank You"),
            png("Emotions/sheet-2.png", "☀️ 😊", "Good Morning", "good morning morning sun", count=6, index=3,
                label="Good Morning"),
            png("Emotions/sheet-2.png", "🌙 😴", "Good Night", "good night night sleep moon", count=6, index=4,
                label="Good Night"),
            png("Emotions/sheet-2.png", "😄 ✌️", "Be Happy", "be happy smile", count=6, index=5, label="Be Happy"),
            png("Emotions/sheet-3.png", "😊 💕", "Happy Heart", "happy smile heart joy", count=10, index=0,
                description="A pink heart smiling happily among little hearts"),
            png("Emotions/sheet-3.png", "😎 ✨", "Cool Heart", "cool sunglasses heart", count=10, index=1,
                description="A purple heart wearing sunglasses"),
            png("Emotions/sheet-3.png", "😘 ❤️", "Kissing Heart", "kiss kissing heart love", count=10, index=2,
                description="A yellow heart winking and blowing a kiss"),
            png("Emotions/sheet-3.png", "😂 💦", "Laughing Heart", "laughing lol haha heart", count=10, index=3,
                description="A blue heart laughing so hard it cries"),
            png("Emotions/sheet-3.png", "😌 💕", "Calm Heart", "calm relieved peaceful heart", count=10, index=4,
                description="A green heart smiling calmly with closed eyes"),
            png("Emotions/sheet-3.png", "😜 ⭐", "Silly Heart", "silly tongue wink playful heart", count=10, index=5,
                description="An orange heart winking with its tongue out"),
            png("Emotions/sheet-3.png", "😍 💕", "Heart Eyes Heart", "heart eyes love crush heart", count=10, index=6,
                description="A pink heart with heart eyes"),
            png("Emotions/sheet-3.png", "😴 ☁️", "Sleepy Heart", "sleepy sleep cloud heart", count=10, index=7,
                description="A blue heart sleeping on a cloud"),
            png("Emotions/sheet-3.png", "🥺 💧", "Teary Heart", "teary sad please heart", count=10, index=8,
                description="A purple heart with teary pleading eyes"),
            png("Emotions/sheet-3.png", "🎧 🎵", "Music Heart", "music headphones chill heart", count=10, index=9,
                description="A pink heart listening to music with headphones"),
        ],
    },
    {
        "id": "hearts", "title": "Hearts", "subtitle": "Cute hearts for every feeling",
        "tint": "#E0457B", "top": "#FFE3EE", "bottom": "#FFF6FA", "ink": ["#F27BA4", "#B8285C"],
        "tray": "Heart with ribbon", "banner_sticker": 6,
        "free": ["Love You", "You're Special", "Thinking of You", "Big Hugs", "Keep Smiling", "Lots of Love"],
        "stickers": [
            png("Hearts/sheet-1.png", "👑 💗", "You're Special", "youre special crown heart", count=6, index=0,
                label="You're Special"),
            png("Hearts/sheet-1.png", "🌙 ✨", "Dream Big", "dream big stars heart", count=6, index=1,
                label="Dream Big"),
            png("Hearts/sheet-1.png", "💌 💚", "Thinking of You", "thinking of you letter heart", count=6, index=2,
                label="Thinking of You"),
            png("Hearts/sheet-1.png", "🎧 💛", "Stay Awesome", "stay awesome music heart", count=6, index=3,
                label="Stay Awesome"),
            png("Hearts/sheet-1.png", "🦋 💙", "Keep Smiling", "keep smiling butterfly heart", count=6, index=4,
                label="Keep Smiling"),
            png("Hearts/sheet-1.png", "🌈 💖", "Always Be Happy", "always be happy rainbow heart", count=6, index=5,
                label="Always Be Happy"),
            png("Hearts/sheet-2.png", "❤️ 👑", "Love You", "love you heart", count=6, index=0,
                label="LOVE YOU"),
            png("Hearts/sheet-2.png", "💜 🎀", "XOXO", "xoxo hugs kisses heart", count=6, index=1,
                label="XOXO"),
            png("Hearts/sheet-2.png", "🤗 💙", "Big Hugs", "big hugs heart", count=6, index=2,
                label="BIG HUGS"),
            png("Hearts/sheet-2.png", "⭐ 💛", "You Shine", "you shine star heart", count=6, index=3,
                label="YOU SHINE"),
            png("Hearts/sheet-2.png", "🌸 💚", "Be Happy", "be happy flowers heart", count=6, index=4,
                label="BE HAPPY"),
            png("Hearts/sheet-2.png", "💗 🎀", "You Are Loved", "you are loved heart", count=6, index=5,
                label="YOU ARE LOVED"),
            png("Hearts/sheet-3.png", "❤️ 👼", "My Heart", "my heart wings", count=9, index=0,
                label="My Heart"),
            png("Hearts/sheet-3.png", "💜 😉", "For You", "for you wink heart", count=9, index=1,
                label="For You"),
            png("Hearts/sheet-3.png", "🎧 🎵", "Music Mood", "music mood headphones heart", count=9, index=2,
                label="Music Mood"),
            png("Hearts/sheet-3.png", "😄 💛", "So Happy", "so happy heart", count=9, index=3,
                label="So Happy"),
            png("Hearts/sheet-3.png", "💕 🍾", "With Love", "with love bottle heart", count=9, index=4,
                label="With Love"),
            png("Hearts/sheet-3.png", "😴 🌙", "Sweet Dreams", "sweet dreams sleep heart", count=9, index=5,
                label="Sweet Dreams"),
            png("Hearts/sheet-3.png", "🌈 ⭐", "Stay Positive", "stay positive rainbow heart", count=9, index=6,
                label="Stay Positive"),
            png("Hearts/sheet-3.png", "🌸 🎀", "Lots of Love", "lots of love flowers heart", count=9, index=7,
                label="Lots of Love"),
            png("Hearts/sheet-3.png", "💎 💙", "Special for You", "special for you diamond heart", count=9, index=8,
                label="Special for You"),
        ],
    },
    {
        "id": "encouragement", "title": "Encouragement", "subtitle": "Cheer someone on",
        "tint": "#1FA59A", "top": "#DDF6F2", "bottom": "#F1FBF9", "ink": ["#4CC9B9", "#169184"],
        "tray": "Glowing star", "banner_sticker": 0,
        "free": ["You Did It", "Keep Going", "You Are Amazing", "Good Job", "Well Done", "So Proud of You"],
        "stickers": [
            png("Encouragement/sheet-1.png", "🎉 🐻", "You Did It", "you did it bear", count=12, index=0,
                label="YOU DID IT!"),
            png("Encouragement/sheet-1.png", "⭐ 🐰", "Great", "great star bunny", count=12, index=1,
                label="Great!"),
            png("Encouragement/sheet-1.png", "☀️ 💪", "Keep Going", "keep going sun", count=12, index=2,
                label="KEEP Going!"),
            png("Encouragement/sheet-1.png", "🐧 💖", "You Are Amazing", "you are amazing penguin", count=12, index=3,
                label="YOU ARE Amazing!"),
            png("Encouragement/sheet-1.png", "🐱 🤩", "Awesome", "awesome cat", count=12, index=4,
                label="AWESOME!"),
            png("Encouragement/sheet-1.png", "🐼 👍", "Good Job", "good job panda", count=12, index=5,
                label="GOOD JOB!"),
            png("Encouragement/sheet-1.png", "🐶 👍", "Well Done", "well done puppy", count=12, index=6,
                label="WELL DONE!"),
            png("Encouragement/sheet-1.png", "🐱 💗", "So Proud of You", "so proud of you kitten", count=12, index=7,
                label="So Proud of You!"),
            png("Encouragement/sheet-1.png", "🐢 ⭐", "Fantastic", "fantastic turtle", count=12, index=8,
                label="Fantastic!"),
            png("Encouragement/sheet-1.png", "🧸 💖", "You Are Special", "you are special teddy bear", count=12, index=9,
                label="You Are Special!"),
            png("Encouragement/sheet-1.png", "🌈 🐧", "Believe in Yourself", "believe in yourself penguin rainbow", count=12, index=10,
                label="Believe in Yourself!"),
            png("Encouragement/sheet-1.png", "🦊 ⭐", "You Make a Difference", "you make a difference fox", count=12, index=11,
                label="You Make a Difference!"),
            png("Encouragement/sheet-2.png", "🏆 🐱", "Super Smart", "super smart cat trophy", count=12, index=0,
                label="Super Smart!"),
            png("Encouragement/sheet-2.png", "📚 🐶", "Great Work", "great work puppy books", count=12, index=1,
                label="Great Work!"),
            png("Encouragement/sheet-2.png", "✏️ 🐰", "Nailed It", "nailed it bunny pencil", count=12, index=2,
                label="Nailed It!"),
            png("Encouragement/sheet-2.png", "✨ 🐧", "Keep Shining", "keep shining penguin", count=12, index=3,
                label="Keep Shining!"),
            png("Encouragement/sheet-2.png", "🐼 🌟", "Brilliant", "brilliant panda", count=12, index=4,
                label="Brilliant!"),
            png("Encouragement/sheet-2.png", "🦉 💖", "You're Amazing", "you're amazing owl", count=12, index=5,
                label="You're Amazing!"),
            png("Encouragement/sheet-2.png", "🐘 👑", "Great Effort", "great effort elephant", count=12, index=6,
                label="Great Effort!"),
            png("Encouragement/sheet-2.png", "🦊 ❤️", "Hooray", "hooray fox heart", count=12, index=7,
                label="Hooray!"),
            png("Encouragement/sheet-2.png", "🧸 👍", "So Clever", "so clever bear", count=12, index=8,
                label="So Clever!"),
            png("Encouragement/sheet-2.png", "🐑 🌸", "Impressive", "impressive lamb flowers", count=12, index=9,
                label="Impressive!"),
            png("Encouragement/sheet-2.png", "🐢 🌱", "Keep Growing", "keep growing turtle", count=12, index=10,
                label="Keep Growing!"),
            png("Encouragement/sheet-2.png", "🦊 ⭐", "Outstanding", "outstanding fox star", count=12, index=11,
                label="Outstanding!"),
        ],
    },
    {
        "id": "inspire", "title": "Inspire", "subtitle": "Kind words to lift every day",
        "tint": "#9B59B6", "top": "#F3E6FA", "bottom": "#FFFBEA", "ink": ["#C38BDB", "#7A3B98"],
        "tray": "Rainbow", "banner_sticker": 0,
        "free": ["You've Got This", "Stay Positive", "Believe in Your Dreams", "You Are Enough", "Keep Going", "Good Vibes Only"],
        "stickers": [
            png("Inspire/sheet-1.png", "💪 ✨", "You've Got This", "youve got this you can do it", count=6, index=0,
                label="You've Got This!"),
            png("Inspire/sheet-1.png", "🌸 💗", "Stay Positive", "stay positive", count=6, index=1,
                label="Stay Positive"),
            png("Inspire/sheet-1.png", "🌈 💗", "You Matter", "you matter", count=6, index=2,
                label="You Matter"),
            png("Inspire/sheet-1.png", "⭐ 💙", "You Are a Blessing", "you are a blessing", count=6, index=3,
                label="You Are a Blessing"),
            png("Inspire/sheet-1.png", "🧸 💗", "Be Kind to Yourself", "be kind to yourself bear", count=6, index=4,
                label="Be Kind to Yourself"),
            png("Inspire/sheet-1.png", "🌈 ☀️", "There Is Hope", "there is hope rainbow", count=6, index=5,
                label="There is Hope"),
            png("Inspire/sheet-2.png", "🏮 💡", "Be a Light", "be a light lantern", count=6, index=0,
                label="Be a Light"),
            png("Inspire/sheet-2.png", "🌙 ⭐", "Believe in Your Dreams", "believe in your dreams", count=6, index=1,
                label="Believe in Your Dreams"),
            png("Inspire/sheet-2.png", "🙏 🌈", "Gratitude Changes Everything", "gratitude changes everything thankful", count=6, index=2,
                label="Gratitude Changes Everything"),
            png("Inspire/sheet-2.png", "🏆 ⭐", "Make Yourself Proud", "make yourself proud trophy", count=6, index=3,
                label="Make Yourself Proud"),
            png("Inspire/sheet-2.png", "🪧 💗", "Keep Going", "keep going sign", count=6, index=4,
                label="Keep Going"),
            png("Inspire/sheet-2.png", "📚 🎓", "Never Stop Learning", "never stop learning books study", count=6, index=5,
                label="Never Stop Learning"),
            png("Inspire/sheet-3.png", "👑 💗", "You Are Enough", "you are enough", count=6, index=0,
                label="You Are Enough"),
            png("Inspire/sheet-3.png", "🌱 💚", "Grow with Grace", "grow with grace plant", count=6, index=1,
                label="Grow with Grace"),
            png("Inspire/sheet-3.png", "☕ 🦋", "Enjoy Little Things", "enjoy little things tea", count=6, index=2,
                label="Enjoy Little Things"),
            png("Inspire/sheet-3.png", "📷 🌻", "Focus the Good", "focus the good camera", count=6, index=3,
                label="Focus the Good"),
            png("Inspire/sheet-3.png", "💕 🌹", "Always Choose Love", "always choose love hearts", count=6, index=4,
                label="Always Choose Love"),
            png("Inspire/sheet-3.png", "🛤️ ☀️", "Embrace the Journey", "embrace the journey path", count=6, index=5,
                label="Embrace the Journey"),
            png("Inspire/sheet-4.png", "🌸 🦋", "Bloom at Your Own Pace", "bloom at your own pace flowers", count=6, index=0,
                label="Bloom at Your Own Pace"),
            png("Inspire/sheet-4.png", "🪄 ⭐", "Trust Your Magic", "trust your magic wand", count=6, index=1,
                label="Trust Your Magic"),
            png("Inspire/sheet-4.png", "🌈 😊", "Good Vibes Only", "good vibes only", count=6, index=2,
                label="Good Vibes Only"),
            png("Inspire/sheet-4.png", "🏆 📜", "Be Proud of How Far You've Come", "be proud of how far youve come", count=6, index=3,
                label="Be Proud of How Far You've Come"),
            png("Inspire/sheet-4.png", "☀️ 🌿", "Better Days Are Coming", "better days are coming sun", count=6, index=4,
                label="Better Days Are Coming"),
            png("Inspire/sheet-4.png", "🏮 🌻", "Let Your Light Shine", "let your light shine lantern", count=6, index=5,
                label="Let Your Light Shine"),
        ],
    },
    {
        "id": "selfcare", "title": "Self-Love & Self-Care", "subtitle": "Me time, every time",
        "tint": "#E5579E", "top": "#FCE3F3", "bottom": "#FFF3FA", "ink": ["#F48FC5", "#B45BE0"],
        "tray": "Lotus",
        "free": ["Self Care", "Self Love", "Me Time", "Relax", "Drink Water", "Just Breathe"],
        "stickers": [
            png("SelfCare/sheet-1.png", "🧘‍♀️ 💕", "Yoga Time", "yoga time exercise", count=17, index=0,
                label="Yoga Time"),
            png("SelfCare/02-meditation.png", "🧘‍♀️ 🪷", "Meditation", "meditation calm zen yoga lotus",
                label="Meditation"),
            png("SelfCare/sheet-1.png", "🥗 💚", "Healthy Food", "healthy food salad", count=17, index=2,
                label="Healthy Food"),
            png("SelfCare/sheet-1.png", "💧 🍋", "Drink Water", "drink water hydrate", count=17, index=3,
                label="Drink Water"),
            png("SelfCare/sheet-1.png", "💖 🌼", "Self Care", "self care", count=17, index=4,
                label="Self Care"),
            png("SelfCare/sheet-1.png", "📒 ✏️", "Daily Planner", "daily planner plan", count=17, index=5,
                label="Daily Planner"),
            png("SelfCare/sheet-1.png", "🏋️‍♀️ 💪", "Workout", "workout gym exercise", count=17, index=7,
                label="Workout"),
            png("SelfCare/sheet-1.png", "🪷 😌", "Relax", "relax calm lotus", count=17, index=8,
                label="Relax"),
            png("SelfCare/sheet-1.png", "🕯️ 📖", "Me Time", "me time candle book", count=17, index=9,
                label="Me Time"),
            png("SelfCare/sheet-1.png", "💄 🎀", "Beauty Time", "beauty time skincare", count=17, index=10,
                label="Beauty Time"),
            png("SelfCare/sheet-1.png", "🛁 🫧", "Spa Day", "spa day bath bubbles", count=17, index=11,
                label="Spa Day"),
            png("SelfCare/sheet-1.png", "😴 🌙", "Good Sleep", "good sleep night rest", count=17, index=12,
                label="Good Sleep"),
            png("SelfCare/sheet-1.png", "👟 🌸", "Go for a Walk", "go for a walk walking", count=17, index=13,
                label="Go for a Walk"),
            png("SelfCare/sheet-1.png", "📵 💻", "Digital Detox", "digital detox phone break", count=17, index=15,
                label="Digital Detox"),
            png("SelfCare/sheet-1.png", "📖 ☕", "Read and Journal", "read journal book", count=17, index=16,
                label="Read & Journal"),
            png("SelfCare/sheet-2.png", "✨ 🌙", "Dream Big", "dream big", count=8, index=0,
                label="Dream Big"),
            png("SelfCare/sheet-2.png", "🌸 💕", "Good Vibes", "good vibes", count=8, index=1,
                label="Good Vibes"),
            png("SelfCare/sheet-2.png", "💖 🌸", "Self Love", "self love", count=8, index=2,
                label="Self Love"),
            png("SelfCare/sheet-2.png", "🌴 🌊", "Chill", "chill relax beach", count=8, index=3,
                label="Chill"),
            png("SelfCare/sheet-2.png", "☀️ 😊", "Stay Positive", "stay positive", count=8, index=4,
                label="Stay Positive"),
            png("SelfCare/sheet-2.png", "😊 🌼", "Be Happy", "be happy smile", count=8, index=5,
                label="Be Happy"),
            png("SelfCare/sheet-2.png", "👑 🎀", "Focus on Yourself", "focus on yourself", count=8, index=6,
                label="Focus on Yourself"),
            png("SelfCare/sheet-2.png", "🌙 ⭐", "Sweet Dreams", "sweet dreams night sleep", count=8, index=7,
                label="Sweet Dreams"),
            png("SelfCare/sheet-3.png", "💖 🌸", "Be Proud", "be proud of how far you've come", count=5, index=0,
                label="be proud of how far you've come"),
            png("SelfCare/sheet-3.png", "🕯️ 😌", "Just Breathe", "just breathe calm candle", count=5, index=1,
                label="just breathe"),
            png("SelfCare/sheet-3.png", "💜 🎀", "You Are Enough", "you are enough", count=5, index=2,
                label="you are enough"),
            png("SelfCare/sheet-3.png", "💗 😴", "Rest Reset Refresh", "rest reset refresh", count=5, index=3,
                label="rest reset refresh"),
            png("SelfCare/sheet-3.png", "💬 💕", "Slow Down", "slow down you're doing great", count=5, index=4,
                label="slow down you're doing great"),
        ],
    },
]


# --------------------------------------------------------------------------- helpers

def fetch(url: str, dest: Path) -> Path:
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as response:
            dest.write_bytes(response.read())
    return dest


def fluent_image(folder: str, skin: bool) -> Image.Image:
    base = folder.lower().replace(" ", "_")
    if skin:
        rel = f"{folder}/Default/3D/{base}_3d_default.png"
    else:
        rel = f"{folder}/3D/{base}_3d.png"
    path = fetch(FLUENT_RAW + urllib.parse.quote(rel), CACHE / "fluent" / f"{base}.png")
    return Image.open(path).convert("RGBA")


def font(size: int) -> ImageFont.FreeTypeFont:
    path = fetch(FONT_URL, CACHE / "Fredoka.ttf")
    f = ImageFont.truetype(str(path), size)
    axes = f.get_variation_axes()
    f.set_variation_by_axes([100 if a["name"] in (b"Width", "Width") else 700 for a in axes])
    return f


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def vertical_gradient(size, top, bottom) -> Image.Image:
    w, h = size
    column = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(h - 1, 1)
        column.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
    return column.resize((w, h))


def fit(img: Image.Image, box: int) -> Image.Image:
    bbox = img.getbbox()
    img = img.crop(bbox) if bbox else img
    scale = box / max(img.size)
    return img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))),
                      Image.LANCZOS)


def die_cut(content: Image.Image, margin: int = MARGIN) -> Image.Image:
    """Centers artwork on a 512 canvas with a white sticker border and a soft shadow."""
    inner = STICKER_SIZE - 2 * (margin + OUTLINE)
    content = fit(content, inner)
    layer = Image.new("RGBA", (STICKER_SIZE, STICKER_SIZE), (0, 0, 0, 0))
    layer.paste(content, ((STICKER_SIZE - content.width) // 2, (STICKER_SIZE - content.height) // 2))

    alpha = layer.getchannel("A").point(lambda a: 255 if a > 24 else 0)
    border = alpha.filter(ImageFilter.MaxFilter(2 * OUTLINE + 1))
    border = border.filter(ImageFilter.GaussianBlur(1.4)).point(lambda a: 0 if a < 70 else min(255, a * 2))

    shadow = border.filter(ImageFilter.GaussianBlur(7)).point(lambda a: a * 30 // 100)
    out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    out.paste((150, 70, 130, 255), (0, 5), shadow)
    out.alpha_composite(Image.merge("RGBA", (*Image.new("RGB", layer.size, "white").split(), border)))
    out.alpha_composite(layer)
    return out


def heart_mask(size: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    points = []
    for i in range(720):
        t = 2 * math.pi * i / 720
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        points.append((size / 2 + x * size / 34, size * 0.46 - y * size / 34))
    ImageDraw.Draw(mask).polygon(points, fill=255)
    return mask


def text_layer(label: str, colors, size: int, max_width: int) -> Image.Image:
    lines = label.split("\n")
    while True:
        f = font(size)
        widths = [f.getbbox(line)[2] - f.getbbox(line)[0] for line in lines]
        if max(widths) <= max_width or size < 40:
            break
        size -= 6
    line_h = int(size * 1.02)
    w, h = max(widths) + 40, line_h * len(lines) + 40
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    for i, line in enumerate(lines):
        draw.text((w / 2, 20 + line_h * i + line_h / 2), line, font=f, fill=255, anchor="mm")
    return mask


def text_sticker(spec, pack) -> Image.Image:
    top, bottom = (hex_rgb(c) for c in pack["ink"])
    s = 1024
    canvas = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    if spec["style"] == "heart":
        heart = heart_mask(s)
        canvas.paste(vertical_gradient((s, s), top, bottom), (0, 0), heart)
        gloss = Image.new("L", (s, s), 0)
        ImageDraw.Draw(gloss).ellipse((s * 0.2, s * 0.14, s * 0.46, s * 0.3), fill=110)
        gloss = ImageChops.multiply(gloss.filter(ImageFilter.GaussianBlur(18)), heart)
        canvas.paste((255, 255, 255, 255), (0, 0), gloss)
        mask = text_layer(spec["label"], pack["ink"], 230, int(s * 0.62))
        mask = mask.rotate(-8, resample=Image.BICUBIC, expand=True)
        stroke = mask.filter(ImageFilter.MaxFilter(17))
        x, y = (s - mask.width) // 2, int(s * 0.47) - mask.height // 2
        canvas.paste(bottom + (255,), (x, y), stroke)
        canvas.paste((255, 255, 255, 255), (x, y), mask)
    else:
        mask = text_layer(spec["label"], pack["ink"], 250, int(s * 0.74))
        pad, edge = 44, 60
        bw, bh = mask.width + 2 * pad, mask.height + 2 * pad
        card = Image.new("RGBA", (bw + 2 * edge, bh + 2 * edge), (0, 0, 0, 0))
        box = (edge, edge, edge + bw, edge + bh)
        shape = Image.new("L", card.size, 0)
        ImageDraw.Draw(shape).rounded_rectangle(box, min(bh // 2, 150), fill=255)
        card.paste(top + (255,), (0, 0), shape)
        inner = Image.new("L", card.size, 0)
        ImageDraw.Draw(inner).rounded_rectangle((box[0] + 12, box[1] + 12, box[2] - 12, box[3] - 12),
                                                min(bh // 2, 150) - 12, fill=255)
        card.paste(vertical_gradient(card.size, (255, 255, 255), hex_rgb(pack["top"])), (0, 0), inner)
        x, y = edge + pad, edge + pad
        card.paste(bottom + (255,), (x, y + 8), mask.filter(ImageFilter.MaxFilter(7)))
        card.paste(vertical_gradient(mask.size, top, bottom), (x, y), mask)
        heart = heart_mask(150)
        card.paste(vertical_gradient((150, 150), top, bottom), (box[2] - 110, box[1] - 50), heart)
        canvas = card.rotate(5, resample=Image.BICUBIC, expand=True)
    return die_cut(canvas)


def rounded(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def art_sticker(spec, reference: Image.Image) -> Image.Image:
    crop = reference.crop(spec["box"])
    scale = 2.2
    crop = crop.resize((round(crop.width * scale), round(crop.height * scale)), Image.LANCZOS)
    return die_cut(rounded(crop, 60))


_sheet_cache: dict[str, list[Image.Image]] = {}


def cut_sheet(file: str) -> list[Image.Image]:
    """Splits a sticker sheet (die-cut stickers on a near-white page) into its stickers,
    in reading order. Each result is the artwork with a thin white base and no background."""
    if file in _sheet_cache:
        return _sheet_cache[file]
    rgb = np.asarray(Image.open(DESIGN / file).convert("RGB")).astype(int)
    low, high = rgb.min(2), rgb.max(2)
    art = ~((low > 200) & (high - low < 16))                    # not paper white or its grey shadow
    art = ndimage.binary_opening(art, iterations=1)

    labels, count = ndimage.label(ndimage.binary_dilation(art, iterations=5))
    sizes = ndimage.sum(art, labels, range(1, count + 1))
    boxes = ndimage.find_objects(labels)

    # Large pieces are sticker bodies; pieces whose boxes overlap belong to one sticker.
    groups: list[dict] = []
    for i in (i for i in range(count) if sizes[i] > 6000):
        y, x = boxes[i]
        box = [x.start, y.start, x.stop, y.stop]
        for g in groups:
            b = g["box"]
            if box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3]:
                g["ids"].append(i + 1)
                g["box"] = [min(b[0], box[0]), min(b[1], box[1]), max(b[2], box[2]), max(b[3], box[3])]
                break
        else:
            groups.append({"ids": [i + 1], "box": box})
    assert len(groups) == 10, f"{file}: found {len(groups)} stickers, expected 10"

    # Small pieces (floating hearts, sparkles) join the nearest sticker body.
    nearest = np.zeros(labels.shape, dtype=int)
    distance = np.full(labels.shape, np.inf)
    for n, g in enumerate(groups):
        d = ndimage.distance_transform_edt(~np.isin(labels, g["ids"]))
        closer = d < distance
        nearest[closer], distance[closer] = n, d[closer]
    piece_size = np.concatenate([[0], sizes])[labels]
    keep = (labels > 0) & (piece_size >= 30) & (distance <= 20)    # drop specks and stray bits
    owner = np.where(keep, nearest, -1)

    # Reading order: top to bottom in rows of two, left to right.
    order = sorted(range(10), key=lambda n: (groups[n]["box"][1] + groups[n]["box"][3]) / 2)
    order = [n for row in range(5)
             for n in sorted(order[2 * row:2 * row + 2], key=lambda n: groups[n]["box"][0])]

    stickers = []
    for n in order:
        mine = art & (owner == n)
        base = ndimage.binary_fill_holes(ndimage.distance_transform_edt(~mine) <= 6)
        alpha = Image.fromarray((base * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1))
        color = rgb.copy()
        paper = (low > 238) & (high - low < 12) & ~ndimage.binary_dilation(mine, iterations=2)
        color[paper] = 255                                      # clean white base, no page tint
        out = Image.fromarray(color.astype(np.uint8)).convert("RGBA")
        out.putalpha(alpha)
        stickers.append(out.crop(alpha.getbbox()))
    _sheet_cache[file] = stickers
    return stickers


def painted_checkerboard_alpha(rgb: np.ndarray) -> np.ndarray:
    """Some exports paint the grey "transparency" checkerboard into the picture. Its grey
    squares, and the light squares between them, form a background connected to the image
    edge; the sticker's colours stop it. The sticker's own white border is rebuilt by die_cut."""
    rgb = rgb.astype(int)
    low, high = rgb.min(2), rgb.max(2)
    neutral = high - low < 14
    grey = neutral & (high >= 190) & (high < 243)               # checker grey, not black ink
    border = np.concatenate([grey[0], grey[-1], grey[:, 0], grey[:, -1]])
    dark = neutral & (high < 48)
    if border.mean() < 0.05 and np.concatenate([dark[0], dark[-1], dark[:, 0], dark[:, -1]]).mean() > 0.5:
        # No checkerboard but a black edge: a plain black background. Black that touches
        # the image edge is background; the stickers' white borders stop it.
        grey = np.zeros_like(grey)
        light = dark
    elif border.mean() < 0.05:
        # No checkerboard: a plain white background (for example a JPEG export). White
        # that touches the image edge is background; coloured outlines stop it.
        grey = np.zeros_like(grey)
        light = neutral & (low >= 235)
    else:
        # Checker square size: typical run length of grey/light along the top rows.
        runs = []
        for row in grey[:8]:
            edges = np.flatnonzero(np.diff(row.astype(int))) + 1
            runs += list(np.diff(edges))
        square = int(np.median(runs)) if runs else 8
        light = neutral & ~grey & ndimage.binary_dilation(grey, iterations=max(2, square))
    labels, _ = ndimage.label(grey | light)
    edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    background = np.isin(labels, edge[edge > 0])
    sticker = ndimage.binary_fill_holes(~background)
    sticker = ndimage.binary_opening(sticker, iterations=2)     # drop leftover checker crumbs
    return np.where(sticker, 255, 0).astype(np.uint8)


def reading_order(boxes) -> list[int]:
    """Indices of (left, top, right, bottom) boxes, top row first, left to right in a row."""
    heights = sorted(b[3] - b[1] for b in boxes)
    row_gap = heights[len(heights) // 2] / 2
    by_y = sorted(range(len(boxes)), key=lambda i: (boxes[i][1] + boxes[i][3]) / 2)
    rows, current, row_y = [], [], None
    for i in by_y:
        y = (boxes[i][1] + boxes[i][3]) / 2
        if current and y - row_y > row_gap:
            rows.append(current)
            current = []
        if not current:
            row_y = y
        current.append(i)
    rows.append(current)
    return [i for row in rows for i in sorted(row, key=lambda i: boxes[i][0])]


_png_cache: dict[tuple, tuple] = {}


def _png_sheet(file: str, count: int | None, sheet: bool, solid: int | None = None) -> tuple:
    """Loads a transparent PNG once and, for a sheet, works out which sticker owns each
    pixel. Returns (pixels, alpha, body, owner, ordered sticker ids)."""
    key = (file, count, sheet, solid)
    if key in _png_cache:
        return _png_cache[key]
    img = Image.open(DESIGN / file).convert("RGBA")
    pixels = np.asarray(img).copy()
    if pixels[..., 3].min() == 255:
        pixels[..., 3] = painted_checkerboard_alpha(pixels[..., :3])
    if solid is not None:
        pixels[..., 3] = np.where(ndimage.binary_fill_holes(pixels[..., 3] >= solid), 255, 0)
    alpha = pixels[..., 3].copy()
    solid = alpha > 128
    labels, pieces = ndimage.label(solid)
    sizes = ndimage.sum(solid, labels, range(1, pieces + 1))
    keep = [i + 1 for i in range(pieces) if sizes[i] >= 0.002 * sizes.max()]
    body = np.isin(labels, keep)
    owner, ordered = None, []
    if sheet:
        # Shrink the stickers until there are `count` separate bodies (stickers whose
        # borders touch split apart), then grow each body back through its own artwork,
        # thick parts first (a watershed). Touching stickers split at their thinnest
        # point, and a thin part (like "zzz") stays with its sticker even when another is closer.
        shrink, seeds = 0, body
        while True:
            seed_labels, seed_count = ndimage.label(seeds)
            seed_sizes = ndimage.sum(seeds, seed_labels, range(1, seed_count + 1))
            bodies = [i + 1 for i in range(seed_count) if seed_sizes[i] >= 0.05 * seed_sizes.max()]
            if count is None or len(bodies) >= count or shrink >= 60:
                break
            shrink += 2
            seeds = ndimage.binary_erosion(body, iterations=shrink)
        assert count is None or len(bodies) >= count, f"{file}: found {len(bodies)} stickers, expected {count}"
        # Extra small pieces (a sparkle that split off) are not stickers: keep the biggest.
        bodies = sorted(bodies, key=lambda i: -seed_sizes[i - 1])[:count] if count else bodies
        slices = ndimage.find_objects(seed_labels)
        boxes = [(slices[i - 1][1].start, slices[i - 1][0].start, slices[i - 1][1].stop, slices[i - 1][0].stop)
                 for i in bodies]
        ordered = [bodies[k] for k in reading_order(boxes)]
        owner = np.where(np.isin(seed_labels, bodies), seed_labels, 0)
        depth = ndimage.distance_transform_edt(body)
        for level in range(shrink, -1, -1):
            allowed = depth > level
            while True:
                grown = ndimage.grey_dilation(owner, size=3)
                new = (owner == 0) & allowed & (grown > 0)
                if not new.any():
                    break
                owner[new] = grown[new]
        # Pixels outside the artwork (soft edges, specks) go to the nearest sticker.
        _, (iy, ix) = ndimage.distance_transform_edt(owner == 0, return_indices=True)
        owner = owner[iy, ix]
    _png_cache[key] = (pixels, alpha, body, owner, ordered)
    return _png_cache[key]


def cut_png(file: str, index: int | None = None, count: int | None = None, solid: int | None = None) -> Image.Image:
    """Cleans a transparent sticker PNG: drops specks and the faint halo that background
    removal leaves around the edge, then crops to the sticker. With `index`, the file is a
    transparent sheet and only that sticker (reading order) is returned."""
    pixels, alpha, body, owner, ordered = _png_sheet(file, count, index is not None, solid)
    pixels = pixels.copy()
    edge = ndimage.binary_dilation(body, iterations=3)
    if index is not None:
        own = owner == ordered[index]
        mine = body & own
        parts, part_count = ndimage.label(mine)
        part_sizes = ndimage.sum(mine, parts, range(1, part_count + 1))
        main = parts == int(np.argmax(part_sizes)) + 1
        near = ndimage.distance_transform_edt(~main) <= 20
        body = np.isin(parts, np.unique(parts[near & mine]))
        # The soft edge must not reach into a neighbour that sits only a few pixels away.
        edge = ndimage.binary_dilation(body, iterations=3) & own
    pixels[..., 3] = np.where(edge, alpha, 0)
    out = Image.fromarray(pixels)
    return out.crop(out.getbbox())


_grid_cache: dict[str, list[Image.Image]] = {}


def cut_grid(file: str, rows) -> list[Image.Image]:
    """Splits a tightly packed sticker sheet using its known row/column layout.
    Every piece of artwork belongs to the grid cell that holds its centre; specks far
    from a sticker's main body are dropped. Returns the stickers in reading order."""
    if file in _grid_cache:
        return _grid_cache[file]
    rgb = np.asarray(Image.open(DESIGN / file).convert("RGB")).astype(int)
    height, width = rgb.shape[:2]
    low, high = rgb.min(2), rgb.max(2)
    art = ~((low > 200) & (high - low < 16))                    # not paper white or its grey shadow
    art = ndimage.binary_opening(art, iterations=1)
    labels, count = ndimage.label(ndimage.binary_dilation(art, iterations=2))
    ids = range(1, count + 1)
    sizes = ndimage.sum(art, labels, ids)
    centres = ndimage.center_of_mass(art, labels, ids)

    cells = [(top, bottom, width * c / cols, width * (c + 1) / cols)
             for top, bottom, cols in rows for c in range(cols)]

    def cell_of(centre):
        y, x = centre
        return next((n for n, (t, b, l, r) in enumerate(cells) if t <= y < b and l <= x < r), None)

    stickers = []
    for n in range(len(cells)):
        pieces = [i + 1 for i in range(count) if sizes[i] >= 30 and cell_of(centres[i]) == n]
        body = np.isin(labels, [i for i in pieces if sizes[i - 1] > 6000])
        assert body.any(), f"{file}: no sticker found in cell {n}"
        near = ndimage.distance_transform_edt(~body) <= 20
        keep = [i for i in pieces if (near & (labels == i)).any()]
        mine = art & np.isin(labels, keep)
        base = ndimage.binary_fill_holes(ndimage.distance_transform_edt(~mine) <= 6)
        alpha = Image.fromarray((base * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1))
        color = rgb.copy()
        paper = (low > 238) & (high - low < 12) & ~ndimage.binary_dilation(mine, iterations=2)
        color[paper] = 255
        out = Image.fromarray(color.astype(np.uint8)).convert("RGBA")
        out.putalpha(alpha)
        stickers.append(out.crop(alpha.getbbox()))
    _grid_cache[file] = stickers
    return stickers


def sticker_banner(sticker: Image.Image, pack) -> Image.Image:
    """Card picture for a category that has no landing-page illustration: one of its
    stickers on the category's soft gradient. The card shows the centre as a square."""
    size = (464, 328)
    banner = vertical_gradient(size, hex_rgb(pack["top"]), hex_rgb(pack["bottom"])).convert("RGBA")
    art = fit(sticker, 300)
    banner.alpha_composite(art, ((size[0] - art.width) // 2, (size[1] - art.height) // 2))
    return banner.convert("RGB")


def save_webp(img: Image.Image, path: Path) -> int:
    for quality in (90, 85, 80, 75, 70, 60, 50):
        buffer = io.BytesIO()
        img.save(buffer, "WEBP", quality=quality, method=6)
        if buffer.tell() <= MAX_WEBP_BYTES:
            path.write_bytes(buffer.getvalue())
            return buffer.tell()
    raise SystemExit(f"{path.name}: WebP is larger than 100 KB")


def save_png(img: Image.Image, path: Path, limit: int) -> int:
    img.save(path, "PNG", optimize=True)
    size = path.stat().st_size
    if size > limit:
        img.quantize(256, method=Image.Quantize.FASTOCTREE).save(path, "PNG", optimize=True)
        size = path.stat().st_size
    if size > limit:
        raise SystemExit(f"{path.name}: {size} bytes is over the {limit} byte limit")
    return size


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def image_set(name: str, img: Image.Image, scale: str = "2x") -> None:
    folder = APP_ASSETS / f"{name}.imageset"
    folder.mkdir(parents=True, exist_ok=True)
    img.save(folder / f"{name}.png", "PNG", optimize=True)
    write_json(folder / "Contents.json", {
        "images": [{"filename": f"{name}.png", "idiom": "universal", "scale": scale}],
        "info": {"author": "xcode", "version": 1},
    })


# --------------------------------------------------------------------------- launch screen

def soft_crop(img: Image.Image, box, edge: int, holes=()) -> Image.Image:
    """Crops `box` with feathered edges, so it blends into the app background.
    `holes` are polygons in sheet pixels that are faded out (parts of other artwork)."""
    crop = img.crop(box).convert("RGBA")
    w, h = crop.size
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rectangle([edge, edge, w - 1 - edge, h - 1 - edge], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(edge / 2))
    if holes:
        hole_mask = Image.new("L", (w, h), 255)
        for poly in holes:
            ImageDraw.Draw(hole_mask).polygon([(x - box[0], y - box[1]) for x, y in poly], fill=0)
        mask = ImageChops.multiply(mask, hole_mask.filter(ImageFilter.GaussianBlur(5)))
    crop.putalpha(mask)
    return crop


def splash_images(reference: Image.Image) -> None:
    """The launch screen shows the hero art in portrait: the "Stickers" title on top and the
    girl with her puppy below. Both come from the hero banner of the landing page design."""
    image_set("SplashTitle", soft_crop(reference, (440, 125, 845, 410), 28,
                                       holes=[[(440, 300), (515, 300), (515, 410), (440, 410)]]))  # puppy's ear
    image_set("SplashCharacter", soft_crop(reference, (0, 40, 542, 460), 34,
                                           holes=[[(452, 40), (542, 40), (542, 347), (486, 340),
                                                   (462, 320), (452, 302)]]))  # the "S" of the title


# --------------------------------------------------------------------------- icons

def app_icon() -> Image.Image:
    """Full-bleed 1024 icon: iOS applies its own rounded mask, so the source's white
    corners and shadow are cropped away and the corners are refilled with the pink."""
    src = Image.open(DESIGN / "AppIcon-source.png").convert("RGB")
    left, top, right, bottom = 50, 57, 1203, 1196        # pink rounded square
    square = src.crop((left, top, right, bottom)).resize((1024, 1024), Image.LANCZOS)
    mask = Image.new("L", square.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((26, 26, 997, 997), 250, fill=255)
    small = square.resize((64, 64), Image.BILINEAR)
    small_mask = mask.resize((64, 64), Image.BILINEAR)
    fill = small.copy()
    for _ in range(40):                                     # spread pink into the corners
        grown = fill.filter(ImageFilter.BoxBlur(2))
        fill = Image.composite(small, grown, small_mask.point(lambda a: 255 if a > 250 else 0))
    fill = fill.resize(square.size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(6))
    return Image.composite(square, fill, mask.filter(ImageFilter.GaussianBlur(4)))


def write_app_icon(icon: Image.Image) -> None:
    folder = APP_ASSETS / "AppIcon.appiconset"
    folder.mkdir(parents=True, exist_ok=True)
    icon.save(folder / "AppIcon-1024.png", "PNG", optimize=True)
    write_json(folder / "Contents.json", {
        "images": [{"filename": "AppIcon-1024.png", "idiom": "universal",
                    "platform": "ios", "size": "1024x1024"}],
        "info": {"author": "xcode", "version": 1},
    })


def write_messages_icon(icon: Image.Image) -> None:
    """Messages extension icon set (Apple: Asset Catalog Format, Messages Extension Icon Type)."""
    wide = icon.resize((1024, 768), Image.BICUBIC).filter(ImageFilter.GaussianBlur(40))
    center = icon.resize((768, 768), Image.LANCZOS)
    feather = Image.new("L", (768, 768), 0)
    ImageDraw.Draw(feather).rectangle((40, 0, 727, 767), fill=255)
    wide.paste(center, (128, 0), feather.filter(ImageFilter.GaussianBlur(28)))

    slots = [  # (idiom, size in points, scale, platform)
        ("iphone", "29x29", 2, None), ("iphone", "29x29", 3, None),
        ("iphone", "60x45", 2, None), ("iphone", "60x45", 3, None),
        ("ipad", "29x29", 2, None), ("ipad", "67x50", 2, None), ("ipad", "74x55", 2, None),
        ("ios-marketing", "1024x1024", 1, None),
        ("universal", "27x20", 2, "ios"), ("universal", "27x20", 3, "ios"),
        ("universal", "32x24", 2, "ios"), ("universal", "32x24", 3, "ios"),
        ("ios-marketing", "1024x768", 1, "ios"),
    ]
    folder = MSG_ASSETS / "iMessage App Icon.stickersiconset"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    images = []
    for idiom, size, scale, platform in slots:
        w, h = (float(v) for v in size.split("x"))
        px = (round(w * scale), round(h * scale))
        name = f"icon-{idiom}-{size}@{scale}x.png"
        source = icon if px[0] == px[1] else wide
        source.resize(px, Image.LANCZOS).save(folder / name, "PNG", optimize=True)
        entry = {"filename": name, "idiom": idiom, "scale": f"{scale}x", "size": size}
        if platform:
            entry["platform"] = platform
        images.append(entry)
    write_json(folder / "Contents.json", {"images": images, "info": {"author": "xcode", "version": 1}})


# --------------------------------------------------------------------------- main

FREE_PER_CATEGORY = 6          # Pro categories: the first 6 stickers are free, the rest need Pro.


def ordered_specs(pack):
    """The pack's stickers in app order, each with its "free" flag.
    `"free": "all"` keeps every sticker free (an optional "first" list leads). Otherwise "free" names the free stickers:
    they come first, in that order, and the others follow in their original order (Pro)."""
    specs = pack["stickers"]
    names = [spec["name"] for spec in specs]
    if pack["free"] == "all":
        # Optional "first": names of stickers to show at the top, in that order.
        first = pack.get("first", [])
        missing = [name for name in first if name not in names]
        assert not missing, f"{pack['id']}: first stickers not found: {missing}"
        lead = [specs[names.index(name)] for name in first]
        rest = [spec for spec in specs if spec["name"] not in first]
        return [dict(spec, free=True) for spec in lead + rest]
    assert len(pack["free"]) == FREE_PER_CATEGORY, f"{pack['id']}: pick {FREE_PER_CATEGORY} free stickers"
    assert len(set(names)) == len(names), f"{pack['id']}: sticker names must be unique"
    missing = [name for name in pack["free"] if name not in names]
    assert not missing, f"{pack['id']}: free stickers not found: {missing}"
    free = [dict(specs[names.index(name)], free=True) for name in pack["free"]]
    pro = [dict(spec, free=False) for spec in specs if spec["name"] not in pack["free"]]
    return free + pro


def build_pack(pack, reference: Image.Image, seen: set) -> dict:
    """Writes one category's sticker PNGs and WebPs, tray icon and card picture.
    Returns its catalog entry. `seen` collects sticker ids, which must be unique."""
    assert len(pack["stickers"]) <= 30, "WhatsApp packs need 3...30 stickers"
    assert "free" in pack, f"{pack['id']}: say which stickers are free (\"all\" or {FREE_PER_CATEGORY} names)"
    stickers = []
    images = []
    aspects = []
    specs = ordered_specs(pack)
    # The banner is picked by its place in the list as written above; find it after reordering.
    banner_name = pack["stickers"][pack["banner_sticker"]]["name"] if "banner_sticker" in pack else None
    for spec in specs:
        slug = spec["name"].lower().replace("!", "").replace("'", "").replace("+", "and").replace("&", "and").replace("-", " ").replace("  ", " ").replace(" ", "-")
        sticker_id = f"{pack['id']}-{slug}"
        # The id is a file name and part of a URL, so keep it to a-z, 0-9 and "-".
        assert all(ch.isascii() and (ch.isalnum() or ch == "-") for ch in sticker_id), sticker_id
        assert sticker_id not in seen, sticker_id
        seen.add(sticker_id)

        if spec["kind"] == "fluent":
            img = die_cut(fluent_image(spec["folder"], spec["skin"]))
            source = "Microsoft Fluent Emoji (MIT)"
        elif spec["kind"] == "text":
            img = text_sticker(spec, pack)
            source = "Text sticker, Fredoka font (OFL)"
        elif spec["kind"] == "png":
            img = die_cut(cut_png(spec["file"], spec.get("index"), spec.get("count"), spec.get("solid")), margin=SHEET_MARGIN)
            source = f"Owner artwork ({spec['file']})"
        elif spec["kind"] == "grid":
            img = die_cut(cut_grid(spec["file"], spec["rows"])[spec["index"]], margin=SHEET_MARGIN)
            source = f"Owner sticker sheet ({spec['file']})"
        elif spec["kind"] == "sheet":
            img = die_cut(cut_sheet(spec["file"])[spec["index"]], margin=SHEET_MARGIN)
            source = f"Love sticker sheet ({spec['file']})"
        else:
            img = art_sticker(spec, reference)
            source = "Stickers landing page illustration"

        images.append(img)
        box = img.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox()
        aspects.append((box[2] - box[0]) / (box[3] - box[1]))
        # The artwork's area (plus a small gap) as fractions of the canvas: the app zooms
        # wide tiles to it, so no part of a taller sticker is cut off.
        art = [max(0, box[0] - SHEET_MARGIN), max(0, box[1] - SHEET_MARGIN),
               min(STICKER_SIZE, box[2] + SHEET_MARGIN), min(STICKER_SIZE, box[3] + SHEET_MARGIN)]
        art_box = [round(v / STICKER_SIZE, 4) for v in (art[0], art[1], art[2] - art[0], art[3] - art[1])]
        png_size = save_png(img, LIBRARY / "png" / f"{sticker_id}.png", MAX_PNG_BYTES)
        webp_size = save_webp(img, LIBRARY / "webp" / f"{sticker_id}.webp")
        label = spec["label"].replace("\n", " ") if spec.get("label") else None
        accessibility = (f'Sticker with text that reads "{label}" in English' if label
                         else spec.get("description") or f"{spec['name']} sticker")
        stickers.append({
            "id": sticker_id,
            "name": spec["name"],
            "emojis": spec["emojis"][:3],
            "keywords": spec["keywords"].split(),
            "accessibilityText": accessibility[:125],
            "artBox": art_box,
            "free": spec["free"],
            "source": source,
        })
        print(f"  {sticker_id:<34} png {png_size // 1024:>3} KB   webp {webp_size // 1024:>3} KB")

    tray = fit(fluent_image(pack["tray"], False), TRAY_SIZE - 8)
    tray_canvas = Image.new("RGBA", (TRAY_SIZE, TRAY_SIZE), (0, 0, 0, 0))
    tray_canvas.paste(tray, ((TRAY_SIZE - tray.width) // 2, (TRAY_SIZE - tray.height) // 2), tray)
    save_png(tray_canvas, LIBRARY / "tray" / f"{pack['id']}.png", MAX_TRAY_BYTES)

    entry = {
        "id": pack["id"],
        "title": pack["title"],
        "subtitle": pack["subtitle"],
        "banner": f"Banner-{pack['id']}",
        "colors": {"tint": pack["tint"], "top": pack["top"], "bottom": pack["bottom"]},
        "wideStickers": sum(aspects) / len(aspects) > 1.3,   # the app shows these 2 per row
        "stickers": stickers,
    }

    if pack["id"] in BANNER_BOXES:
        banner = reference.crop(BANNER_BOXES[pack["id"]])
    elif "banner_file" in pack:
        # A picture made only for the category card (not one of its stickers).
        banner = sticker_banner(die_cut(cut_png(pack["banner_file"]), margin=SHEET_MARGIN), pack)
    else:
        banner = sticker_banner(images[[sp["name"] for sp in specs].index(banner_name)], pack)
    image_set(f"Banner-{pack['id']}", banner)
    return entry


def main() -> None:
    reference = Image.open(DESIGN / "LandingPage-reference.png").convert("RGB")

    for sub in ("png", "webp", "tray"):
        if (LIBRARY / sub).exists():
            shutil.rmtree(LIBRARY / sub)
        (LIBRARY / sub).mkdir(parents=True)

    catalog = {"publisher": "Stickers App", "packs": []}
    seen = set()
    for pack in PACKS:
        if len(pack["stickers"]) < 3:
            # WhatsApp packs need at least 3 stickers: the category waits until it has them.
            print(f"  skipping {pack['id']}: {len(pack['stickers'])} sticker(s), needs 3 to appear")
            continue
        catalog["packs"].append(build_pack(pack, reference, seen))

    write_json(LIBRARY / "catalog.json", catalog)

    image_set("Hero", reference.crop(HERO_BOX))
    image_set("CloudsFooter", reference.crop(CLOUDS_BOX))
    splash_images(reference)

    icon = app_icon()
    write_app_icon(icon)
    write_messages_icon(icon)
    print(f"Done: {len(seen)} stickers in {len(PACKS)} packs.")


if __name__ == "__main__":
    main()
