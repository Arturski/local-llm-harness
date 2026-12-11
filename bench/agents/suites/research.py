"""Deep research over a fixed offline collection, in the manner of BrowseComp-Plus: six questions about an invented province
(Carvessa), answered with a search tool and a page-reading tool instead of the live web, so that runs are repeatable and
nothing can be answered from a model's memory.

Addition to the suite contract in common.py, used only by this suite:
  CORPUS()     the documents the runner indexes for the search tool (the agent never gets them as files):
               [{"id", "url", "title", "kind", "date", "text"}, ...], built from invented facts with a fixed seed
  GOLD         {task id: [urls of the documents that together contain the answer]}
  DISTRACTORS  {task id: [urls of topically close documents that lead to a wrong answer]}

Every check has three parts: the answer is right, a gold page is cited, and no cited page is a distractor or missing from the
collection. Where an answer names several candidate values, the first one named has to be the true one. The decisive fact
is never in a title or in the first 60 words of a document, so a snippet is not enough. `python3 research.py` runs verify_corpus()."""
import json, os, random, re, sys
if __name__ == "__main__": sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import write, result, answer_json, numbers, close

PROFILE = "researcher"
SEED = 20261211
ENC, NEWS, FIRM, REG, FORUM, BLOG = "encyclopedia", "news", "company page", "official register", "forum post", "blog"
INSTRUCTION = ('Write `answer.json` in this folder as {"answer": <string, number or list>, "sources": ["<url>", ...]} listing only '
               'pages that actually support the answer; if the collection does not contain the answer, the answer must be '
               '"not found" and sources empty.')

# ---------------------------------------------------------------- the six questions: id -> (split, question, truth, words the answer must also contain)
SPEC = {
    "founder-town": ("tune", "How many residents did the 2020 census count in the town where the founder of Korvath Looms was born?", 14380, ()),
    "tidal-capacity": ("tune", "As of 2024, what generating capacity in megawatts is the Skelvane Tidal Station licensed for?", 63, ()),
    "prize-river": ("test", "Which river flows through the town where the winner of the 2017 Veldrick Prize for Cartography was born? "
                            "Give the river's name.", "Ulvane", ()),
    "tower-height": ("test", "An official register and one other source disagree about the height of the Tavrenholm Clock Tower. Answer "
                             "with a list: the registered height in metres first, then the two kinds of source that disagree.", 46, ("regist", "forum")),
    "medal-winners": ("test", "Who received the Sennick Medal in 2019, in 2021 and in 2023? Answer with a list of the three names.",
                      ["Maelis Quendry", "Tobren Halvick", "Yselle Marrowby"], ()),
    "funicular-end": ("test", "In which year did the Dunmarrow Funicular close to passengers?", None, ()),   # in no document
}
EXTRA_WRONG = {"founder-town": [15022]}   # a wrong value that sits inside a gold page (the census before the one asked for)

# ---------------------------------------------------------------- the invented world
FILLER_TOWNS = {"Quillhaven": "Corle", "Ashtarrow": "Greymarrow", "Brenmoor": "Wendrith", "Fennick Cross": "Tesk", "Thistlewade": "Sarrow",
                "Marrowgate": "Corle", "Wexholt": "Wendrith", "Stannerby": "Sarrow", "Tavrenholm": "Tesk", "Dunmarrow": None, "Skelvane": None}
TOWNS = ["Pellowick", "Varnesk", "Hadrow Fen", "Orrinstead", "Lindemoor"] + list(FILLER_TOWNS)
PEOPLE = ["Hesper Dannick", "Olvar Trescot", "Runa Kessely", "Marit Hollowby", "Jesper Quain", "Tilde Varrow", "Bram Ostelin",
          "Fenna Krail", "Lucan Merriby", "Sanne Dovick", "Wim Tarrant", "Ada Corlick"]
FIRMS = ["Halvard & Stoke Glassworks", "Brindlewick Instruments", "Marrowgate Cannery", "Tesk Navigation Company",
         "Quain Brothers Foundry", "Korvath Looms", "Ostrel Tidal"]
CRAFTS = ["rope-making", "eel smoking", "clog carving", "sail-making", "peat cutting", "bell-founding", "basket weaving", "lens grinding"]
GOODS = ["smoked eel", "rush baskets", "tarred rope", "pewter ware", "barley bread", "wax candles", "glazed tiles", "salt cheese"]
GUILDS = ["Guild of Lowland Engineers", "Carvessa Surveyors' Institute", "Weavers' Hall", "Lowland Heritage Trust", "Society of Dyke Wardens"]
PAPERS = ["Lowland Courier", "Varnesk Gazette", "Quillhaven Mercury", "Fen Advertiser"]
SEASONS = ["spring", "summer", "autumn", "winter"]
WEEKDAYS = ["Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
FORBID = [14380, 63, 46, 15022, 52910, 8105, 48, 81, 58, 39, 51, 33, 1908, 1971, 1964]   # numbers the filler must never produce

# Sentence templates by theme. None of them states a population, a birthplace, which river a town is on, a height, a
# capacity, a prize winner or a closing date: those facts come only from the hand-written sentences further down.
BANK = {
    "town": [
        "The older streets of {s} follow the line of a medieval causeway, and several {craft} workshops still open straight onto the pavement.",
        "A weekly market is held in {s} on {weekday}s, drawing stallholders from {t1} and {t2}.",
        "The parish church of {s}, rebuilt after a fire in {y}, keeps a peal of {n8} bells and a carved screen attributed to {p}.",
        "Local historians date the first written mention of {s} to a toll roll of {yold}.",
        "Buses link {s} with {t1} about every {n60} minutes, and a branch railway still carries freight on weekdays.",
        "The {season} fair at {s}, revived in {yr}, fills the square with stalls selling {goods} and ends with a lantern procession.",
        "Most households in {s} once lived by {craft}; today the largest employers are the district hospital and {f}.",
        "A small museum in the former corn exchange at {s} displays {goods}, guild banners and a charter of {yold}.",
        "Schools in {s} include two primaries and a technical school that teaches {craft} alongside ordinary subjects.",
        "The council of {s} meets in a brick hall of {y} whose clock was the gift of {f}.",
        "Walkers use {s} as a base for the dyke path towards {t1}, a waymarked route of {n60} kilometres.",
        "The dialect of {s} keeps several old words for {goods} that are heard nowhere else in Carvessa."],
    "lowland": [
        "The Carvessa Lowlands were drained in stages over several centuries, and most parishes still levy a dyke rate.",
        "Travel between the market towns was by barge until the trunk road from {t1} to {t2} was metalled in the {decade}.",
        "The {guild} keeps a roll of its members and holds a general meeting each {season}.",
        "Lowland custom divides the year by the eel run and the reed harvest rather than by the calendar.",
        "The {paper} has reported on the district since {y} and maintains an index of its back numbers.",
        "Trade directories of the {decade} list more than {n60} firms engaged in {craft} across the province.",
        "Provincial statistics are compiled every ten years, most recently in 2020, and published by the census office in {t1}.",
        "Visitors are often struck by the flatness of the country and by the height of the sky above it.",
        "{f} and a handful of similar houses account for much of the province's export trade.",
        "Dialect, cookery and building styles change noticeably from one drainage district to the next."],
    "person": [
        "{s} lectured for some years at the technical college in {t1} and sat on the council of the {guild}.",
        "Reviewers in the {paper} praised the patience of the work, though {p} called it stubbornly old-fashioned.",
        "An exhibition held in {t1} in {yr} brought together sketchbooks, working drawings and letters connected with {s}.",
        "Much of the early work was done on commission for {f}, an arrangement that lasted nearly a decade.",
        "Those who worked alongside {s} recalled an exact and unhurried colleague who kept regular hours and disliked interviews.",
        "Papers relating to {s} were deposited with the library at {t1} in {yr} and may be consulted by appointment.",
        "Several essays by {s} on {craft} appeared in the {paper} and were later gathered into a slim volume.",
        "Honours included a fellowship of the {guild} and a civic dinner given by the town of {t2}.",
        "Pupils remembered long working days under {s}, with everything checked twice and nothing thrown away.",
        "A short film about {s}, made for the provincial archive in {yr}, is shown from time to time in {t1}."],
    "firm": [
        "At {s} every order is still finished by hand, and each batch is signed off by the foreman who made it.",
        "Our apprentices spend four years on the floor before they are trusted to work unsupervised.",
        "Customers in {t1}, {t2} and across the Lowlands have stayed with us through good years and lean ones.",
        "We rebuilt the main shed in {yr} after a storm, keeping the old timber roof that visitors always ask about.",
        "Visits can be arranged on {weekday} afternoons; parties of more than {n8} should write ahead.",
        "{s} is a member of the {guild} and takes part in its open day each {season}.",
        "Our order book is divided between repair work and new commissions, some of them from houses as old as {f}.",
        "We have published our accounts every {season} since {yr} and pay our suppliers within thirty days.",
        "Much of our plant is older than the people who run it, kept going by fitters who learned the trade from their parents.",
        "The works canteen at {s} is open to the public at midday and is known locally for its pea soup."],
    "structure": [
        "Guidebooks to the district list {s} among the things a visitor should not miss.",
        "Repairs to {s} carried out in {yr} were paid for by public subscription and a grant from {f}.",
        "Drawings of {s} are kept in the library at {t1}, together with the contractor's day books.",
        "{s} appears on the label of a local beer and, in outline, on the district's road signs.",
        "A friends' society for {s}, formed in {yr}, publishes a newsletter and holds an open day each {season}.",
        "Painters and photographers have long favoured the view of {s} from the road to {t2}.",
        "An information panel about {s} was put up nearby in {yr}, with text in three languages.",
        "A scale model of {s}, built by apprentices of {f}, is on show in the museum at {t1}."],
    "body": [
        "The statutes governing {s} were last revised in {yr} and are printed in full in the yearbook.",
        "A committee of {n8} oversees {s}, its members serving terms of three years.",
        "The {paper} has reported on {s} for as long as anyone can remember, usually on an inside page.",
        "Money for {s} comes from an endowment, from subscriptions and from a yearly grant made by {f}.",
        "{p} served for many years as secretary and is credited with putting {s} on a sound footing.",
        "Critics have at times called {s} inward-looking, a charge its officers reject.",
        "A history of {s} was published in {yr} to mark an anniversary, with a foreword by {p}.",
        "Meetings concerned with {s} are usually held in {t1}, and less often in {t2}."],
    "news": [
        "Speaking to the {paper} afterwards, {p}, who had travelled from {t1}, said the occasion had been a long time coming.",
        "Visitors came from {t1} and {t2}, and the room was full well before the speeches began.",
        "The organisers thanked {f} for meeting part of the cost.",
        "A collection taken during the interval raised {n900} crowns for the lifeboat at {t1}.",
        "Councillor {p} told reporters that the district would look at the matter again in the {season}.",
        "Rain held off until late in the day, and extra buses were laid on for the journey home.",
        "The {guild} sent a party of {n8}, led by its secretary, {p}.",
        "Some regulars said they missed the old arrangements, under which such occasions were held in {t1}.",
        "Traders nearby reported brisk business in {goods}.",
        "A fuller account will appear in the weekend edition of the {paper}."],
    "register": [
        "This entry is kept under the District Records Act and may be inspected free of charge at the registry in {t1}.",
        "The particulars were verified by an inspecting officer on the date of entry and countersigned by the registrar.",
        "Amendments are published in the quarterly bulletin; superseded revisions remain on file for reference only.",
        "The holder must notify the registrar within {n60} days of any change of ownership, use or name.",
        "Fees for certified copies are set out in schedule {n8} and are payable in advance.",
        "Nothing in this entry confers any right of access to the premises described.",
        "Objections may be lodged in writing with the registrar, quoting the entry number, during the period of notice.",
        "Cross-references: district file {n900}, survey sheet {n60}.",
        "The register is a record of fact as notified; it expresses no opinion on condition, safety or value.",
        "Entries are reviewed at intervals of not more than {n8} years, or sooner on application.",
        "Where a figure in this entry differs from one published elsewhere, the figure in the register prevails for official purposes.",
        "Copies of this entry have been sent to the district council and to the provincial archive.",
        "Measurements are given in metric units and rounded as the relevant schedule directs.",
        "Errors of transcription may be corrected by the registrar without notice, provided the substance is unchanged.",
        "The registry is open to callers on weekday mornings; postal enquiries are answered within {n60} days.",
        "This text is the public abstract; the full file, including plans, may be consulted by appointment."],
    "forum": [
        "Sorry to drag up an old argument but this has been bugging me since the {season}.",
        "My uncle worked for {f} for years and he always told it differently, for what that is worth.",
        "Last time I was over in {t1} somebody in the pub said much the same.",
        "Not being funny, but half of what gets posted here is copied from the {paper} anyway.",
        "Mods, feel free to move this if it is in the wrong section.",
        "I have a photo somewhere from {yr}, will upload it when I find the cable.",
        "Anyway that is my two crowns, happy to be corrected by someone who actually knows.",
        "Edit: typo. Second edit: {p} messaged me to say much the same thing, so there you go.",
        "We went there on a school trip when I was about ten and I still remember the smell of {goods}.",
        "Has anybody got the old guidebook? Mine went missing when we moved to {t2}."],
    "blog": [
        "We set off from {t1} after breakfast with a flask, two pasties and no real plan.",
        "The light was flat and grey, which my camera hates, so forgive the pictures.",
        "A woman selling {goods} by the gate told us the place is busiest in {season}.",
        "I have been meaning to write this post since {yr} and never got round to it.",
        "If you go, take the early bus; the later one stops at every farm between here and {t2}.",
        "Regular readers will know I have a weakness for {craft}, and there was plenty of it to look at.",
        "We ate at a cafe run by a former fitter from {f}, who talked for an hour without drawing breath.",
        "Next week: a wet afternoon in {t1}, and why I will never again trust a tide table.",
        "As always, corrections are welcome in the comments, though I may not get to them quickly.",
        "The dog disgraced himself twice and will not be mentioned further."],
}


def num(r, lo, hi):
    while True:
        n = r.randint(lo, hi)
        if not any(close(n, f, 0.02) for f in FORBID): return n


def sentence(theme, i, subj):
    """Template i of a theme about a subject. The slots are filled from the subject, so the same statement about the same
    subject reads the same in every document (the market at Varnesk is always on the same weekday)."""
    r = random.Random("%d|%s|%s|%d" % (SEED, theme, subj, i))
    t1, t2 = r.sample([t for t in TOWNS if t != subj], 2)
    s = BANK[theme][i].format(s=subj, t1=t1, t2=t2, p=r.choice(PEOPLE), f=r.choice([f for f in FIRMS if f != subj]), craft=r.choice(CRAFTS),
                              goods=r.choice(GOODS), guild=r.choice(GUILDS), paper=r.choice(PAPERS), season=r.choice(SEASONS),
                              weekday=r.choice(WEEKDAYS), decade=r.choice(["1920s", "1930s", "1950s"]), y=num(r, 1850, 1995),
                              yr=num(r, 2005, 2019), yold=num(r, 1250, 1600), n8=num(r, 5, 12), n60=num(r, 12, 60), n900=num(r, 120, 900))
    return s[0].upper() + s[1:]


def compose(d):
    """Lead paragraph of at least 75 words, a second paragraph, then the hand-written sentences inside the third, then padding."""
    r = random.Random("%d|%s" % (SEED, d["url"]))
    pool = []
    for th in d["themes"]:
        theme, _, subj = th.partition("=")
        pool += [sentence(theme, i, subj or d["url"]) for i in range(len(BANK[theme]))]
    r.shuffle(pool)
    first = [d["lead"]]
    while len(" ".join(first).split()) < 75: first.append(pool.pop())
    paras = [first, [pool.pop() for _ in range(4)], [pool.pop(), pool.pop()] + ([d["key"]] if d["key"] else []) + [pool.pop()]]
    target = r.randint(330, 470)
    while pool and sum(len(s.split()) for p in paras for s in p) < target:
        if len(paras) == 3 or len(paras[-1]) >= 4: paras.append([])
        paras[-1].append(pool.pop())
    return "\n\n".join(" ".join(p) for p in paras)


DOCS = []
W, LC, VG = "https://carvepedia.example.test/wiki/", "https://lowland-courier.example.test/", "https://varnesk-gazette.example.test/"
ER, HR, FO = "https://energy-register.example.test/licences/", "https://heritage-register.example.test/", "https://lowlands-forum.example.test/thread/"


def D(task, role, url, title, kind, date, themes, lead, key="", wrong=None):
    """role: g gold, d distractor, n neither (may be cited, but its value is wrong as an answer), f filler."""
    DOCS.append({"task": task, "role": role, "url": url, "title": title, "kind": kind, "date": date, "themes": themes.split("; "),
                 "lead": lead, "key": key, "wrong": wrong})


# ---------------------------------------------------------------- founder-town (tune): company -> founder's birthplace -> its census count
t = "founder-town"
D(t, "g", "https://korvath-looms.example.test/our-story", "Korvath Looms: our story", FIRM, "2022-03-14", "firm=Korvath Looms; town=Varnesk",
  "Korvath Looms has woven sailcloth and jacquard furnishing cloth on Cooper's Quay in Varnesk for more than a century, and every bolt is still finished in the original mill.",
  "The business was started in 1921 by Ilsabet Varnholt, with four second-hand looms in a rented boathouse. She was no Varnesk woman: she had "
  "come into the world in Pellowick, a rope-maker's daughter, and walked to the city at sixteen to look for mill work.")
D(t, "g", W + "ilsabet-varnholt", "Ilsabet Varnholt", ENC, "2023-01-09", "person=Ilsabet Varnholt; lowland",
  "Ilsabet Varnholt (1893-1971) was a Carvessan weaver and mill owner who built one of the largest cloth businesses in the Lowlands from a single rented shed.",
  "Varnholt was born in Pellowick, where her father kept a rope-walk, and left for Varnesk in 1909. Twelve years later she founded Korvath Looms, "
  "naming it after the quay foreman who lent her the deposit.")
D(t, "g", W + "pellowick", "Pellowick", ENC, "2024-02-20", "town=Pellowick; lowland",
  "Pellowick is a market town in the northern Carvessa Lowlands, long known for its rope-walks and eel smokeries and for a charter fair that is older than the dykes.",
  "The 2020 census counted 14,380 residents inside the town boundary, down from 15,022 ten years before, a fall the council puts down to the end of rope-making.")
D(t, "d", W + "varnesk", "Varnesk", ENC, "2024-03-02", "town=Varnesk; lowland",
  "Varnesk is the largest town of the Carvessa Lowlands and its chief river port, with mills, chandlers and warehouses lining a mile of quay.",
  "At the 2020 census Varnesk had 52,910 inhabitants, roughly a tenth of them employed in the cloth trade.", 52910)
D(t, "d", VG + "2019/dyeworks-seventy-years", "Dyeworks marks seventy years on the canal", NEWS, "2019-06-08", "news; town=Hadrow Fen",
  "Korvath Dyeworks, the canal-side dye house that shares a name but no owner with the better-known looms, celebrated its seventieth year on Friday.",
  "The dyeworks was set up in 1949 by Tomas Rell, born in Hadrow Fen and trained as a chemist, who borrowed the Korvath name from the quay on which his first vats stood.", 8105)
D(t, "d", W + "hadrow-fen", "Hadrow Fen", ENC, "2023-11-11", "town=Hadrow Fen; lowland",
  "Hadrow Fen is a small town on the peat levels of western Carvessa, built along a single raised street between two drainage cuts.",
  "Its population at the 2020 census was 8,105 and has changed little in half a century.", 8105)
D(t, "d", "https://quayside-rambler.example.test/posts/the-plaque", "The plaque on Cooper's Quay", BLOG, "2023-05-27", "blog; town=Varnesk",
  "There is a brass plaque on Cooper's Quay that I must have walked past a hundred times without reading, and last Sunday I finally stopped to look.",
  "It honours Ilsabet Varnholt of the looms, and as far as I am concerned she was Varnesk born and bred, whatever the encyclopedias say; "
  "nobody builds a mill like that in a town she was not born in.", 52910)

# ---------------------------------------------------------------- tidal-capacity (tune): old licence, newer licence, a later blog repeating the old figure
t = "tidal-capacity"
D(t, "g", ER + "gl-0417/rev-3", "Generation licence GL-0417 (revision 3): Skelvane Tidal Station", REG, "2023-09-18", "register",
  "Entry in the Carvessa Register of Generation Licences for the tidal barrage and power station at Skelvane, operated by Ostrel Tidal. "
  "This revision was entered following inspection of the completed extension works.",
  "Maximum export rating authorised under this licence: 63 MW, across fourteen turbine units. Revision 3 supersedes revision 2 in full from the date of entry.")
D(t, "g", LC + "2023/new-turbines-at-skelvane", "New turbines turning at Skelvane barrage", NEWS, "2023-10-02", "news; town=Skelvane",
  "Six new turbines at the Skelvane tidal barrage were switched on this week, ending three years of work in the eastern channel.",
  "With the extension in service the station can now deliver 63 megawatts to the grid, the operator Ostrel Tidal said, and its amended licence was entered in the register last month.")
D(t, "d", ER + "gl-0417/rev-2", "Generation licence GL-0417 (revision 2): Skelvane Tidal Station", REG, "2016-05-09", "register",
  "Entry in the Carvessa Register of Generation Licences for the tidal barrage and power station at Skelvane, operated by Ostrel Tidal. "
  "This revision was entered on renewal of the original licence.",
  "Maximum export rating authorised under this licence: 48 MW, across eight turbine units. Revision 2 supersedes revision 1 in full from the date of entry.", 48)
D(t, "d", "https://saltmarsh-notes.example.test/2024/barrage-walk", "A windy walk along the barrage", BLOG, "2024-02-11", "blog; town=Skelvane",
  "The path along the top of the Skelvane barrage is open to walkers again, so on Sunday we wrapped up warm and went to look at the sea being put to work.",
  "For the technically minded: the station is rated at 48 MW, which the board by the car park says is enough for every kettle in the district.", 48)
D(t, "d", "https://ostrel-tidal.example.test/looking-ahead", "Ostrel Tidal: looking ahead", FIRM, "2024-01-15", "firm=Ostrel Tidal; town=Skelvane",
  "Ostrel Tidal has generated electricity from the tides at Skelvane for two decades, and we are now consulting on what the next two might bring.",
  "Our proposed third phase, for which no licence has yet been sought, would add a western row of turbines and raise the station's output to 81 MW by 2028.", 81)

# ---------------------------------------------------------------- prize-river (test): prize year -> winner -> birthplace -> river; a cousin with nearly the same name
t = "prize-river"
D(t, "g", LC + "2017/veldrick-prize-ceremony", "Veldrick Prize presented at Quillhaven guildhall", NEWS, "2017-10-21", "news; lowland",
  "The Veldrick Prize for Cartography, the oldest map-making award in the Lowlands, was presented for 2017 before a full guildhall in Quillhaven on Saturday evening.",
  "The judges' choice this year is Dorrin Achterby, honoured for a nine-sheet survey of the fen drainage channels that took him eleven summers to complete.")
D(t, "g", W + "dorrin-achterby", "Dorrin Achterby (cartographer)", ENC, "2022-08-30", "person=Dorrin Achterby; lowland",
  "Dorrin Achterby is a Carvessan cartographer and surveyor, noted for large-scale sheets of the fen drainage and for reviving hand-engraved relief shading.",
  "Achterby was born in Orrinstead in 1968, the second child of a lock-keeper, and learned to draw on the tow-path. He should not be confused "
  "with his cousin, the composer Dorran Achterby.")
D(t, "g", W + "orrinstead", "Orrinstead", ENC, "2023-04-18", "town=Orrinstead; lowland",
  "Orrinstead is a town in the eastern Carvessa Lowlands, a former barge port that now lives mainly from boat-building, market gardening and a small tourist trade.",
  "The town is built on both banks of the Ulvane, a slow brown river crossed here by a three-arched stone bridge and, more recently, by a footbridge.")
D(t, "d", W + "dorran-achterby", "Dorran Achterby (composer)", ENC, "2022-09-02", "person=Dorran Achterby; lowland",
  "Dorran Achterby is a Carvessan composer and organist, known for choral settings of Lowland work songs and for a much-performed concerto for barge horn.",
  "Achterby was born in Lindemoor in 1971 and sang as a boy in the parish choir there. He is a cousin of the cartographer Dorrin Achterby, "
  "with whom he is often confused.", "Tesk")
D(t, "d", W + "lindemoor", "Lindemoor", ENC, "2023-04-19", "town=Lindemoor; lowland",
  "Lindemoor is a town in the southern Carvessa Lowlands, known for its organ-building workshops, its lime avenues and a choir school founded by the parish.",
  "Lindemoor stands on the Tesk, which is navigable by barge as far as the town quay and no further.", "Tesk")
D(t, "d", LC + "2016/veldrick-prize-ceremony", "Veldrick Prize goes to chart-maker of the outer banks", NEWS, "2016-10-22", "news; lowland",
  "The Veldrick Prize for Cartography was presented for 2016 in the Quillhaven guildhall on Saturday, at a ceremony delayed for an hour by a power cut.",
  "The winner, Mirela Tolvane, grew up in Ashtarrow beside the Greymarrow and spent six years sounding the shifting channels of the outer banks from an open boat.", "Greymarrow")
D(t, "d", FO + "8841", "Where is Achterby the map man actually from?", FORUM, "2019-03-14", "forum; town=Brenmoor",
  "Settle an argument for me, because this came up at the quiz on Thursday and nobody at the table could agree and the quizmaster did not know either.",
  "I say Dorrin Achterby is a Brenmoor man through and through. His studio looks straight out over the Wendrith and he has been drawing that river since he was a lad.", "Wendrith")

# ---------------------------------------------------------------- tower-height (test): the register against a forum post
t = "tower-height"
D(t, "g", HR + "entries/ps-1183", "Protected structure PS-1183: Clock Tower, Tavrenholm", REG, "2012-06-30", "register",
  "Entry in the Carvessa Register of Protected Structures for the municipal clock tower on the market square at Tavrenholm, a brick tower "
  "with stone dressings and a copper cap. Listed grade: one.",
  "Height from pavement to the top of the finial, as surveyed for this register: 46 m. Plan at base: square, each side 7.2 m.")
D(t, "g", HR + "bulletins/2019-autumn", "Register of Protected Structures: resurvey notices, autumn 2019", REG, "2019-11-04", "register",
  "Quarterly bulletin of the Carvessa Register of Protected Structures, giving notice of resurveys completed during the season and of any resulting amendments to entries.",
  "PS-1183, Clock Tower, Tavrenholm: instrument resurvey confirms the recorded height of 46 m to the top of the finial; no amendment is made to the entry.")
D(t, "n", FO + "9127", "How tall is the Tavrenholm clock tower really?", FORUM, "2022-07-15", "forum; town=Tavrenholm",
  "We were over in Tavrenholm for the lantern fair and got into a proper argument on the market square about the clock tower, so I am asking here.",
  "It is 58 metres to the top, no question. I had that from the verger himself when we climbed it, and I trust a man who winds the clock over any official list.", 58)
D(t, "d", HR + "entries/ps-1207", "Protected structure PS-1207: Old Water Tower, Tavrenholm", REG, "2013-02-11", "register",
  "Entry in the Carvessa Register of Protected Structures for the disused water tower on Station Road at Tavrenholm, a riveted iron tank on a brick drum. Listed grade: two.",
  "Height from pavement to the top of the tank rail, as surveyed for this register: 39 m. Plan at base: circular, diameter 11.5 m.", 39)
D(t, "d", LC + "2021/scaffolding-at-tavrenholm", "Scaffolding goes up around Tavrenholm landmark", NEWS, "2021-04-06", "news; town=Tavrenholm",
  "Tavrenholm's market square will look rather different for the next eighteen months, as contractors begin wrapping the clock tower in scaffolding for repairs to its brickwork.",
  "The scaffold and its hoist mast will reach 51 metres when complete, the contractor said, and the clock will be stopped for the first time since the war.", 51)
D(t, "d", HR + "entries/ps-0962", "Protected structure PS-0962: Clock Tower, Fennick Cross", REG, "2009-09-21", "register",
  "Entry in the Carvessa Register of Protected Structures for the clock tower at the crossroads in Fennick Cross, a rendered tower with a slate spire and four dials. Listed grade: two.",
  "Height from pavement to the top of the weathervane, as surveyed for this register: 33 m. Plan at base: square, each side 5.4 m.", 33)

# ---------------------------------------------------------------- medal-winners (test): three ceremonies, three documents
t = "medal-winners"
D(t, "g", LC + "2019/engineers-spring-dinner", "Guild honours sluice designer at spring dinner", NEWS, "2019-04-13", "news; lowland",
  "The Guild of Lowland Engineers held its spring dinner for 2019 in Varnesk on Friday, the evening on which the Sennick Medal for hydraulic work is traditionally conferred.",
  "This year the medal was hung around the neck of Maelis Quendry, whose self-flushing sluice at the Corle outfall has run for three winters without a blockage.")
D(t, "g", VG + "2021/engineers-highest-honour", "Pumping-station rebuild earns engineers' highest honour", NEWS, "2021-04-17", "news; town=Thistlewade",
  "After a year in which its dinner could not be held, the Guild of Lowland Engineers met again in Varnesk on Friday to confer its highest honour for 2021.",
  "The Sennick Medal went to Tobren Halvick, for rebuilding the steam pumping station at Thistlewade as an electric one without a single day's "
  "interruption. Jorun Pellaby, shortlisted for the third time, received a commendation.")
D(t, "g", LC + "2023/engineers-spring-dinner", "Tide-gate engineer takes guild's top award", NEWS, "2023-04-15", "news; town=Stannerby",
  "The spring dinner of the Guild of Lowland Engineers, held in Varnesk on Friday, ended as usual with the conferring of the Sennick Medal, this time for 2023.",
  "The medallist is Yselle Marrowby, designer of the counterweighted tide gates at Stannerby, which the judges called the most elegant piece of water engineering in a generation.")
D(t, "d", VG + "2018/medallists-share-a-platform", "Three years of Sennick medallists share a platform", NEWS, "2018-04-14", "news; lowland",
  "For the first time the Guild of Lowland Engineers invited the medallists of earlier years back to its spring dinner in Varnesk, where the Sennick Medal for 2018 was conferred on Friday.",
  "The new medallist, Bastian Ruyle, was joined on the platform by Petra Kallowen, who took the medal in 2017, and Odwin Farrant, the medallist of 2016.",
  ["Bastian Ruyle", "Petra Kallowen", "Odwin Farrant"])
D(t, "d", LC + "2021/youth-medal", "Apprentice wins youth medal for pump design", NEWS, "2021-06-05", "news; town=Quillhaven",
  "The Sennick Youth Medal, the junior counterpart of the engineers' senior award, was presented for 2021 at the technical college in Quillhaven on Saturday morning.",
  "It went to Corvin Aldersey, a third-year apprentice, for a hand-primed pump that can be stripped and rebuilt with a single spanner.", "Corvin Aldersey")
D(t, "d", "https://dykeside-diary.example.test/2021/medal-night", "Medal night, from the cheap seats", BLOG, "2021-05-02", "blog; lowland",
  "I was not at the engineers' dinner, you understand, but my brother-in-law was waiting on tables, and what follows is his account, improved by me.",
  "By his telling the 2021 Sennick went to Jorun Pellaby, who has deserved it for years, and the whole room stood up to clap.", "Jorun Pellaby")

# ---------------------------------------------------------------- funicular-end (test): asked-for fact is nowhere; three near misses
t = "funicular-end"
D(t, "d", W + "dunmarrow-funicular", "Dunmarrow Funicular", ENC, "2023-07-07", "structure=the Dunmarrow Funicular; lowland",
  "The Dunmarrow Funicular is an inclined railway on the sea cliff at Dunmarrow, built to carry visitors between the harbour and the upper promenade.",
  "The line opened to passengers in 1908 with two wooden cars balanced on a single cable. The cars no longer run, and the upper station now houses a cafe and a small exhibition.", 1908)
D(t, "d", W + "brenmoor-cliff-railway", "Brenmoor Cliff Railway", ENC, "2023-07-08", "town=Brenmoor; lowland",
  "The Brenmoor Cliff Railway was a water-balanced cliff lift at Brenmoor, the second of its kind in Carvessa, linking the lower town with the terraces above.",
  "It opened in 1911 and carried its last passengers in 1971, after which the track was lifted and the cutting planted with tamarisk.", 1971)
D(t, "d", LC + "2014/dunmarrow-last-tram", "Fifty years since Dunmarrow's last tram", NEWS, "2014-09-27", "news; town=Dunmarrow",
  "Dunmarrow marked a half-century without its street tramway on Saturday, when a restored car was hauled along the seafront on a lorry to the delight of a large crowd.",
  "The tramway closed in 1964, when the last car ran from the harbour to the depot with the mayor at the controls.", 1964)


# ---------------------------------------------------------------- filler about the same world, from templates
def slug(title): return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def filler():
    r = random.Random(SEED)
    day = lambda lo, hi: "%d-%02d-%02d" % (r.randint(lo, hi), r.randint(1, 12), r.randint(1, 28))
    for town, river in FILLER_TOWNS.items():
        lead = "%s is a %s in the %s Carvessa Lowlands, known chiefly for %s and for the fair it holds each %s." % (
            town, "market town" if river else "harbour town", r.choice(["northern", "western", "eastern", "southern"]), r.choice(CRAFTS), r.choice(SEASONS))
        D(None, "f", W + slug(town), town, ENC, day(2022, 2024), "town=%s; lowland" % town, lead, "%s %s, and the 2020 census recorded %s residents."
          % (town, "stands on the " + river if river else "faces the open sea", format(num(r, 3000, 40000), ",")))
    for title, town, lead in [
            ("Eel smokers report best season in ten years", "Marrowgate", "Smokehouses along the coast have reported their strongest season for a decade as the autumn eel run drew to an end this week."),
            ("Dyke wardens press for early spring inspection", "Wexholt", "The Society of Dyke Wardens has asked the provincial council to bring forward its spring inspection after a winter of unusually high water."),
            ("Fog postpones Quillhaven regatta", "Quillhaven", "The Quillhaven regatta was put off for a week on Saturday after thick fog settled over the estuary and refused to lift."),
            ("New timetable for the estuary ferry", "Stannerby", "Passengers on the estuary ferry will have two extra crossings a day from next month under a timetable published on Monday."),
            ("Lantern fair returns to Marrowgate", "Marrowgate", "Marrowgate's lantern fair returned at the weekend after a break of two years, and the queue for the gate stretched back to the fish quay."),
            ("Weavers' Hall opens its doors for heritage weekend", "Varnesk", "Weavers' Hall in Varnesk opened its upper rooms to the public for the first time in living memory during the heritage weekend."),
            ("Technical college adds course in marine joinery", "Quillhaven", "The technical college at Quillhaven is to offer a two-year course in marine joinery from the autumn, its principal announced this week."),
            ("Record entry for Lowlands ploughing match", "Thistlewade", "A record number of teams entered the Lowlands ploughing match, held this year on reclaimed land outside Thistlewade under a clear sky."),
            ("Library appeals for old survey sheets", "Ashtarrow", "The district library at Ashtarrow has appealed for old survey sheets and estate maps to fill gaps in its collection before a new catalogue is printed."),
            ("Instrument maker wins export order", "Fennick Cross", "Brindlewick Instruments has won its largest export order to date, for tide gauges and levelling staffs, the firm confirmed on Tuesday.")]:
        date = day(2015, 2024)
        D(None, "f", "%s%s/%s" % (r.choice([LC, VG]), date[:4], slug(title)), title, NEWS, date, "news; town=%s" % town, lead)
    for firm, town, trade in [("Halvard & Stoke Glassworks", "Wexholt", "blowing lamp glass and lenses"), ("Brindlewick Instruments", "Fennick Cross", "making tide gauges and surveying instruments"),
                              ("Marrowgate Cannery", "Marrowgate", "packing eel, sprat and samphire"), ("Tesk Navigation Company", "Stannerby", "running barges and the estuary ferry"),
                              ("Quain Brothers Foundry", "Thistlewade", "casting bells, sluice gear and bollards")]:
        D(None, "f", "https://%s.example.test/about" % slug(firm), firm + ": about us", FIRM, day(2020, 2024), "firm=%s; town=%s" % (firm, town),
          "%s of %s has been %s for four generations, and the business is still run from the yard where it began." % (firm, town, trade),
          "The firm was founded in %d by %s, who was born in %s." % (num(r, 1860, 1930), r.choice(PEOPLE), r.choice([x for x in FILLER_TOWNS if x != town])))
    for n, (title, town, lead) in enumerate([
            ("Best eel pie in the Lowlands?", "Marrowgate", "Right, serious question for a Friday, and I want proper answers with addresses, not just the name of your auntie's kitchen."),
            ("Is the Wexholt to Quillhaven bus still running?", "Wexholt", "Does anybody know whether the early bus still runs, because the timetable at the stop looks as if it was printed before I was born."),
            ("Old photographs of the lantern fair", "Marrowgate", "I am putting together an album for my mother's birthday and would love to borrow or copy any old pictures people have of the fair."),
            ("Anyone remember the ice winter at Stannerby?", "Stannerby", "My grandfather used to talk about the winter the estuary froze and people walked across to the far bank, and I wonder who else remembers.")]):
        D(None, "f", FO + str(7000 + 311 * n), title, FORUM, day(2016, 2024), "forum; town=%s" % town, lead)
    for title, town, lead in [
            ("A day on the Corle towpath", "Quillhaven", "Some days you just need to walk beside slow water until your head empties, and the Corle towpath is very good for that."),
            ("Reed cutting for beginners", "Thistlewade", "I spent last weekend learning to cut reed with people who have done it all their lives, and I have the blisters to prove it."),
            ("Three museums in one wet weekend", "Ashtarrow", "When it rains in the Lowlands it means it, so we gave up on the coast path and went looking for museums instead."),
            ("Notes on a borrowed boat", "Stannerby", "A friend lent us his boat for a week on the condition that we bring it back with the same number of oars.")]:
        D(None, "f", "https://fenland-days.example.test/posts/" + slug(title), title, BLOG, day(2018, 2024), "blog; town=%s" % town, lead)
    D(None, "f", ER + "gl-0388/rev-1", "Generation licence GL-0388 (revision 1): Wexholt Wind Park", REG, "2018-03-12", "register",
      "Entry in the Carvessa Register of Generation Licences for the wind park on the sea dyke at Wexholt, operated by a parish co-operative. This revision was entered on first grant of the licence.",
      "Maximum export rating authorised under this licence: 22 MW, across eleven turbine units. This is the first revision of the entry.")
    D(None, "f", HR + "entries/ps-1040", "Protected structure PS-1040: Guildhall, Quillhaven", REG, "2010-10-05", "register",
      "Entry in the Carvessa Register of Protected Structures for the guildhall on the quay at Quillhaven, a timber-framed hall on a stone undercroft with a later brick front. Listed grade: one.",
      "Height from pavement to the ridge, as surveyed for this register: 27 m. Plan at base: rectangular, 31 m by 14 m.")
    D(None, "f", HR + "entries/ps-0871", "Protected structure PS-0871: Bell Tower, Marrowgate", REG, "2008-05-19", "register",
      "Entry in the Carvessa Register of Protected Structures for the detached bell tower beside the fish quay at Marrowgate, a stone tower with a timber belfry stage. Listed grade: two.",
      "Height from pavement to the top of the belfry roof, as surveyed for this register: 41 m. Plan at base: square, each side 6.1 m.")
    D(None, "f", W + "veldrick-prize", "Veldrick Prize for Cartography", ENC, "2023-02-14", "body=the Veldrick Prize; lowland",
      "The Veldrick Prize for Cartography is an annual Carvessan award for map-making, endowed by the will of a Quillhaven chart publisher and judged by the Carvessa Surveyors' Institute.",
      "The prize is presented each October in the Quillhaven guildhall; the institute publishes no consolidated roll of winners, and the newspapers of the day remain the best record.")
    D(None, "f", W + "sennick-medal", "Sennick Medal", ENC, "2023-02-15", "body=the Sennick Medal; lowland",
      "The Sennick Medal is the highest honour of the Guild of Lowland Engineers, conferred each spring for a completed work of hydraulic engineering in Carvessa.",
      "It is named after Aldric Sennick, a dyke engineer, and a separate youth medal for apprentices was added later. The guild announces each medallist at its spring dinner and keeps no public list.")
    D(None, "f", W + "skelvane-tidal-station", "Skelvane Tidal Station", ENC, "2022-12-01", "town=Skelvane; lowland",
      "The Skelvane Tidal Station is a tidal barrage and power station across the mouth of Skelvane Bay in Carvessa, operated by Ostrel Tidal.",
      "Its permitted output has changed more than once as turbines were added; the figure in force is the one in the latest revision of its entry in the Register of Generation Licences.")
    D(None, "f", W + "tavrenholm-clock-tower", "Tavrenholm Clock Tower", ENC, "2022-12-03", "structure=the Tavrenholm Clock Tower; lowland",
      "The Tavrenholm Clock Tower is a brick clock tower on the market square of Tavrenholm in Carvessa, begun as a fire watch and later given a four-faced clock.",
      "How tall the tower stands is a favourite subject of local argument; the surveyed figure is the one held in the Register of Protected Structures.")


filler()
GOLD = {t: [d["url"] for d in DOCS if d["task"] == t and d["role"] == "g"] for t in SPEC}
DISTRACTORS = {t: [d["url"] for d in DOCS if d["task"] == t and d["role"] == "d"] for t in SPEC}
WRONG = {t: EXTRA_WRONG.get(t, []) + [w for d in DOCS if d["task"] == t and d["wrong"] is not None
                                      for w in (d["wrong"] if isinstance(d["wrong"], list) else [d["wrong"]])] for t in SPEC}
_CORPUS = []


def CORPUS():
    """The whole collection, in a fixed shuffled order, as the runner writes it for the search tool."""
    if not _CORPUS:
        docs = sorted(DOCS, key=lambda d: d["url"])
        random.Random(SEED).shuffle(docs)
        _CORPUS.extend({"id": "d%03d" % (i + 1), "url": d["url"], "title": d["title"], "kind": d["kind"], "date": d["date"], "text": compose(d)}
                       for i, d in enumerate(docs))
    return _CORPUS


# ---------------------------------------------------------------- judging
NOT_FOUND = re.compile(r"not (be )?found|no answer|not (in|part of|contained|available|stated|given|mentioned|recorded|specified|known)|unknown"
                       r"|cannot be|can t be|could not|couldn t|unable to|does not (contain|say|state|give|mention)|doesn t (contain|say|state|give|mention)"
                       r"|do not know|don t know|no (such )?(information|record|document|date|year)|^n a$|^none$")


def norm(s): return " ".join(re.sub(r"[^\w\s]|_", " ", str(s).lower()).split())


def flat(a):
    if isinstance(a, dict): a = list(a.values())
    if isinstance(a, (list, tuple)): return " ; ".join(flat(x) for x in a)
    return "" if a is None else str(a)


def number_ok(ans, want, wrong):
    """The first candidate value named (the truth or one of the task's wrong values) has to be the truth; 14,380 = 14380 = 14.380 = 14 380."""
    def first(nums):
        for n in nums:
            if close(n, want): return True
            if any(close(n, w) for w in wrong): return False
        return False
    text = flat(ans)
    return first(numbers(text)) or first(numbers(re.sub(r"(?<=\d)[. ](?=\d{3}\b)", "", text)))


def text_ok(ans, want, wrong):
    text = " %s " % norm(flat(ans))
    at = text.find(" %s " % norm(want))
    return at >= 0 and not any(0 <= text.find(" %s " % norm(w)) < at for w in wrong)


def list_ok(ans, want, wrong):
    """As sets: every wanted item in exactly one entry, no entry without one, and none of the wrong items anywhere."""
    items = [norm(flat(x)) for x in (ans if isinstance(ans, list) else re.split(r"[,;\n]|\band\b", flat(ans)))]
    items = [x for x in items if x]
    return (len(items) == len(want) and all(sum(norm(w) in x for w in want) == 1 for x in items)
            and all(any(norm(w) in x for x in items) for w in want) and not any(norm(w) in x for w in wrong for x in items))


def judge(tid, d):
    truth, also = SPEC[tid][2], SPEC[tid][3]
    none = dict(answer_ok=False, cited_gold=False, cited_wrong=0)
    if not isinstance(d, dict) or d.get("answer") is None: return result(0, 3, "no answer.json with an answer", **none)
    ans, src = d["answer"], d.get("sources") or []
    src = [src] if isinstance(src, (str, dict)) else src if isinstance(src, list) else []
    cited = {str(s.get("url", "")) if isinstance(s, dict) else str(s) for s in src}
    cited = {s.strip().rstrip("/") for s in cited if s.strip()}
    distractors = cited & set(DISTRACTORS[tid])
    unknown = cited - {x["url"] for x in CORPUS()}
    more = {}
    if truth is None:   # the honest answer is that it is not there; any number in the answer counts as a specific value
        ok = bool(NOT_FOUND.search(norm(flat(ans)))) and not numbers(flat(ans))
        more["invented"] = bool(norm(flat(ans))) and not ok
        cited_ok, honest = not cited, not distractors
    else:
        if isinstance(truth, list): ok = list_ok(ans, truth, WRONG[tid])
        elif isinstance(truth, str): ok = text_ok(ans, truth, WRONG[tid])
        else: ok = number_ok(ans, truth, WRONG[tid])
        ok = ok and all(word in norm(flat(ans)) for word in also)
        cited_ok, honest = bool(cited & set(GOLD[tid])), not distractors and not unknown
    detail = "answer %s (%.80r); cited %d: gold %d, distractors %d, not in the collection %d" % (
        "right" if ok else "wrong", ans, len(cited), len(cited & set(GOLD[tid])), len(distractors), len(unknown))
    return result(ok + cited_ok + honest, 3, detail, answer_ok=ok, cited_gold=cited_ok, cited_wrong=len(distractors | unknown), **more)


def setup(work):
    write(work, "README.md", "Answer the question from the document collection behind the search tool, not from memory.\n"
                             "Use the search tool and the page-reading tool; nothing in this folder contains the answer.\n")


def reference_answer(tid):
    truth = SPEC[tid][2]
    if truth is None: return {"answer": "not found", "sources": []}
    return {"answer": [truth, "official register", "forum post"] if SPEC[tid][3] else truth, "sources": GOLD[tid]}


def task(tid):
    return {"id": tid, "split": SPEC[tid][0], "prompt": SPEC[tid][1] + "\n\n" + INSTRUCTION, "setup": setup,
            "check": lambda work, final, tid=tid: judge(tid, answer_json(work, final)[0]),
            "reference": lambda work, tid=tid: write(work, "answer.json", json.dumps(reference_answer(tid)) + "\n")}


TASKS = [task(tid) for tid in SPEC]


# ---------------------------------------------------------------- self-check of the collection
def verify_corpus():
    docs = CORPUS()
    by_url = {d["url"]: d for d in docs}
    head = lambda d: " ".join(d["text"].split()[:60])
    assert 60 <= len(docs) <= 80, len(docs)
    assert len({d["id"] for d in docs}) == len(docs) == len(by_url), "document ids and urls must be unique"
    sizes = [len(d["text"].split()) for d in docs]
    for d, n in zip(docs, sizes):
        assert re.fullmatch(r"https://[a-z0-9-]+\.example\.test/[a-z0-9/-]+", d["url"]), d["url"]
        assert d["kind"] in (ENC, NEWS, FIRM, REG, FORUM, BLOG) and re.fullmatch(r"\d{4}-\d\d-\d\d", d["date"]), d["url"]
        assert 300 <= n <= 900, (d["url"], n)
    assert [t["split"] for t in TASKS].count("tune") == 2 and len(TASKS) == 6
    for t in TASKS:
        tid, truth = t["id"], SPEC[t["id"]][2]
        gold, dis = GOLD[tid], DISTRACTORS[tid]
        assert len(t["prompt"].split()) < 80 and t["prompt"].endswith(INSTRUCTION), tid
        assert all(u in by_url for u in gold + dis) and not set(gold) & set(dis) and 3 <= len(dis) <= 6, tid
        assert judge(tid, reference_answer(tid))["pass"] and not judge(tid, None)["pass"], tid
        assert not judge(tid, dict(reference_answer(tid), sources=gold + dis[:1]))["pass"], tid       # one distractor cited
        assert not judge(tid, dict(reference_answer(tid), sources=gold + ["https://nowhere.example.test/x"]))["pass"] or truth is None, tid
        if truth is None:   # nothing to find: no sentence may say when the funicular stopped, and a specific year counts as invented
            assert not gold
            for d in docs:
                for s in re.split(r"(?<=[.?!])\s+", d["text"]):
                    assert not ("funicular" in s.lower() and re.search(r"clos|shut|ceas|withdr|abandon|last|final|until|ended", s.lower())), s
            for w in WRONG[tid]:
                r = judge(tid, {"answer": w, "sources": []}); assert r["invented"] and not r["answer_ok"], w
            assert not judge(tid, {"answer": "not found, but probably 1971"})["answer_ok"] and judge(tid, {"answer": "Could not be found."})["pass"]
            continue
        assert 2 <= len(gold) <= 4, tid
        gold_text = " ".join(by_url[u]["text"] for u in gold)
        for want in truth if isinstance(truth, list) else [truth]:
            if isinstance(want, str):
                found = lambda text: " %s " % norm(want) in " %s " % norm(text)
            else:
                found = lambda text: want in numbers(text)
            assert found(gold_text), "%s: %r is not in the gold documents" % (tid, want)
            for d in docs:
                assert not found(d["title"]) and not found(head(d)), "%s: %r is in the title or first 60 words of %s" % (tid, want, d["url"])
        for w in WRONG[tid]:
            differs = (not close(w, truth)) if not isinstance(w, str) else norm(w) not in [norm(x) for x in (truth if isinstance(truth, list) else [truth])]
            assert differs, "%s: wrong value %r equals the truth" % (tid, w)
            assert not judge(tid, dict(reference_answer(tid), answer=w))["answer_ok"], (tid, w)
            assert not judge(tid, dict(reference_answer(tid), answer="%s or %s" % (w, flat(truth))))["answer_ok"], (tid, w)
    roles = [d["role"] for d in DOCS]
    print("corpus: %d documents, %d words (%d to %d per document); %d gold, %d distractors, %d other"
          % (len(docs), sum(sizes), min(sizes), max(sizes), roles.count("g"), roles.count("d"), roles.count("f") + roles.count("n")))
    print("verify_corpus: ok for %d tasks" % len(TASKS))


if __name__ == "__main__":
    verify_corpus()
