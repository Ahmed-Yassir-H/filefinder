"""Documents and questions for the final quality test.

Every person, company, number and address is invented.

These were written after the search settings were frozen, and saved in Git
before the first run. Do not tune anything with them: once settings are changed
because of these questions, the score no longer shows how unseen questions do.
"""

from typing import NamedTuple


class Question(NamedTuple):
    text: str
    answer: str | None  # the right file, or None if no file has the answer
    page: int  # 0 when the file has no page numbers
    kind: str
    fact: str = ""  # for AI answers: must be in a right answer, if given


# File name -> pages. The name decides the real file format. Names starting with
# "scan" become PDFs that contain only pictures, so they need text recognition.
DOCUMENTS: dict[str, list[str]] = {
    # Money
    "20260301.pdf": [
        "Lantern Bank\nAccount summary for February 2026\nOpening balance RM 2,310.55. Closing "
        "balance RM 1,987.20. Interest earned RM 0.41.",
        "Your savings plan\nYou move RM 150 into savings automatically on the 25th of each month. "
        "You can change this in the app or at any branch.",
    ],
    "CC_stmt.pdf": [
        "Lantern Bank credit card\nMinimum payment RM 55.00 by 18 April 2026. If you pay late, a "
        "charge of RM 12 is added. Your spending limit is RM 6,000."
    ],
    "doc1.docx": [
        "Loan agreement between Lantern Bank and Test Borrower\nAmount borrowed: RM 38,000 for a "
        "used hatchback. Monthly instalment: RM 612 for 72 months. The first payment is due on 5 "
        "June 2025. Paying the whole loan early does not cost extra."
    ],
    "ptptn-ish.txt": [
        "Pinjaman pelajaran\nJumlah pinjaman: RM 24,000. Bayaran balik bermula enam bulan selepas "
        "tamat pengajian, sebanyak RM 200 sebulan."
    ],
    "budget FINAL v2 (use this one).md": [
        "# Monthly budget\n\nGroceries: RM 550\nPetrol: RM 220\nEating out: RM 180\nPhone: RM 45\n\n"
        "Goal: save enough for a new sofa by November."
    ],
    "shares.pdf": [
        "Pebble Fund annual letter\nThe fund grew by 4.2 percent this year. Fees were 0.9 percent. "
        "Investors can withdraw their money within five working days of asking."
    ],
    # Home
    "IMG-0098.jpg": [
        "KEDAI PERABOT CONTOH\nResit jualan\nMeja makan kayu: RM 749.00\nPenghantaran: 3 Mac 2026"
    ],
    "scan_a.pdf": [
        "Water heater service report\nThe heating element was replaced. The next check is due in "
        "January 2028.\nTechnician: Test Worker"
    ],
    "aircond.txt": [
        "Servis penghawa dingin\nTarikh servis terakhir: 11 Februari 2026. Penapis telah dicuci dan "
        "gas ditambah. Servis seterusnya dalam masa enam bulan."
    ],
    "hoa letter 7.pdf": [
        "Maple Court Residents Association\nFrom 1 May, rubbish is collected on Tuesdays and "
        "Fridays only. Put recycling in the blue bins. Do not leave large items in the corridor."
    ],
    "keys.docx": [
        "Notes for the house sitter\nThe spare key is with the neighbour in unit 4B. Water the "
        "ferns every two days. The alarm must be switched on before leaving."
    ],
    "paint.md": [
        "Living room colours\n\nWalls: Quiet Dune, two coats. Trim: Cotton White. One large tin was "
        "enough for the walls, with a little left over."
    ],
    "pest.pdf": [
        "Laporan kawalan serangga\nAnai-anai dijumpai di bawah tangga. Rawatan telah dibuat pada 7 "
        "Januari 2026 dan dijamin selama setahun."
    ],
    "xq22.pdf": [
        "Solid Oak Flooring: care guide\nWipe spills at once. Do not use a steam mop. Put felt pads "
        "under chair legs to prevent scratches.",
        "Fixing marks\nRub light scratches with a walnut. For deep damage, replace the board. Spare "
        "boards should be stored flat in a dry place.",
    ],
    # Study
    "Untitled document (12).docx": [
        "Final year project proposal\nTitle: a low-cost sensor that warns farmers before a flood. "
        "Supervisor: Dr Placeholder. The prototype must be shown in week 11."
    ],
    "sem2.pdf": [
        "Imaginary University class schedule, second semester\nOperating Systems: Monday 2 pm, Lab "
        "3. Linear Algebra: Wednesday 9 am, Room 12. Technical Writing: Friday 11 am, online."
    ],
    "rubric.pdf": [
        "How your presentation is marked\nContent 40 percent, slides 20 percent, speaking 25 "
        "percent, answering questions 15 percent. Going over ten minutes loses marks."
    ],
    "lib.txt": [
        "Peringatan perpustakaan\nBuku 'Pengenalan Ekonomi' perlu dipulangkan sebelum 19 April. "
        "Denda lewat ialah 50 sen sehari."
    ],
    "notes_wk6.md": [
        "# Biology, week 6\n\nPlants turn sunlight, water and carbon dioxide into sugar and oxygen. "
        "This happens in the chloroplasts. Leaves look green because they reflect green light."
    ],
    "history notes old.docx": [
        "The printing press\nBefore printing, books were copied by hand and were very expensive. "
        "Cheaper books helped more people learn to read, and ideas travelled faster."
    ],
    "sijil.pdf": [
        "Sijil penyertaan\nDengan ini disahkan bahawa Pelajar Contoh telah menyertai pertandingan "
        "robotik peringkat negeri pada 14 September 2025 dan mendapat tempat ketiga."
    ],
    "group chat summary.txt": [
        "Team tasks\nTest Student A writes the introduction. Test Student B makes the charts. "
        "Everyone meets on Sunday at 8 pm to practise the talk."
    ],
    # Work
    "Offer.pdf": [
        "Blue Kettle Cafe\nWe would like you to join us as a weekend barista, starting on 2 "
        "August. The hourly rate is RM 11.50. Please wear black shoes.",
        "Shifts\nSaturday 7 am to 3 pm and Sunday 10 am to 6 pm. Tell the manager at least two "
        "days ahead if you cannot come.",
    ],
    "cv_new_NEW.docx": [
        "Test Person\nSkills: Python, spreadsheets, customer service. Experience: volunteer tutor "
        "for two years. Languages: Malay, English and some Mandarin."
    ],
    "ref letter.pdf": [
        "To whom it may concern\nTest Person worked in my shop for eighteen months. They were "
        "honest, on time and patient with difficult customers. I recommend them warmly."
    ],
    "wfh.docx": [
        "Remote work rules\nStaff may work from home up to two days a week. Meetings are held "
        "between 10 am and 4 pm. Use the company laptop and lock it when you walk away."
    ],
    "claim-form-march.pdf": [
        "Tuntutan perjalanan\nPerjalanan ke Ipoh untuk mesyuarat pelanggan: 410 km. Tol: RM 48.60. "
        "Jumlah tuntutan: RM 301.10. Diluluskan oleh pengurus."
    ],
    "interview qs.md": [
        "Questions to ask them\n\n- What does a normal day look like?\n- How is good work noticed?\n"
        "- Who would I learn from?\n\nBring two printed copies of my portfolio."
    ],
    # Health
    "eye.pdf": [
        "Bright View Opticians\nRight eye -2.25, left eye -1.75. New lenses are recommended for "
        "driving at night. Your next eye test is due in March 2027."
    ],
    "scan_b.pdf": [
        "Physiotherapy plan\nBend and straighten the knee ten times, three times a day.\nPut ice on "
        "it for fifteen minutes in the evening.\nNo running for six weeks."
    ],
    "allergy.docx": [
        "Test results\nStrong reaction to peanuts and shellfish. Mild reaction to dust. Carry the "
        "injector pen at all times and tell restaurants before ordering."
    ],
    "gigi2.txt": [
        "Selepas cabut gigi bongsu\nJangan makan makanan panas selama 24 jam. Kumur dengan air garam "
        "mulai hari kedua. Hubungi klinik jika darah tidak berhenti."
    ],
    "sleep-log.md": [
        "Sleep diary\n\nMonday 6 hours, Tuesday 5 hours, Wednesday 7 hours. I sleep worse after "
        "coffee in the afternoon. Try stopping at noon."
    ],
    "derma.pdf": [
        "Dermawan Darah\nTerima kasih atas sumbangan darah anda pada 22 Mac 2026. Jenis darah anda "
        "ialah O positif. Anda boleh menderma semula selepas tiga bulan."
    ],
    # Travel and transport
    "BK-88120.pdf": [
        "Coral Ferry ticket\nLeaving Test Jetty at 10.15 am on 9 August 2026 for Pulau Rekaan. Seat "
        "C14. Arrive 45 minutes early. Each passenger may bring one bag of 15 kg."
    ],
    "hotel thing.pdf": [
        "Seabreeze Lodge booking\nTwo nights from 9 August, one room with a sea view. Breakfast is "
        "included. Cancel at least three days before arrival to avoid a charge."
    ],
    "packing.txt": [
        "For the island\nSunscreen, snorkel mask, light jacket, power bank, motion sickness pills, "
        "cash because the shops do not take cards."
    ],
    "visa_info.docx": [
        "Student visa checklist\nPassport valid for at least 18 months, two photos with a white "
        "background, bank statements for three months, and the university's acceptance letter."
    ],
    "tayar.jpg": ["BENGKEL TAYAR CONTOH\nTukar empat tayar: RM 880.00\nJaminan tayar: 2 tahun"],
    "lesen.pdf": [
        "Notis pembaharuan lesen memandu\nLesen anda tamat pada 30 Jun 2026. Bawa kad pengenalan dan "
        "gambar terbaharu ke kaunter. Bayaran ialah RM 30 setahun."
    ],
    "accident.docx": [
        "What happened on 12 March\nI was waiting at the traffic light when a white van touched my "
        "back bumper. Nobody was hurt. The other driver agreed to pay for the repair."
    ],
    "train.md": [
        "Getting to campus\n\nTake the green line to Dummy Station, then bus 402. The whole trip "
        "takes about 50 minutes. The last bus back leaves at 10.40 pm."
    ],
    # Shopping and devices
    "order_5521.pdf": [
        "Order confirmation 5521-XK\nOne pair of noise-cancelling headphones, colour graphite, RM "
        "459. Delivery between 3 and 5 June. Send them back within 30 days if you do not like them."
    ],
    "warranty card scan.png": [
        "Warranty card\nCoffee machine model BRW-300\nCovered for 36 months from 20 May 2025"
    ],
    "printer.txt": [
        "If the printer shows a flashing orange light, the paper is stuck. Open the back cover, pull "
        "the sheet out slowly and close it again. Do not use force."
    ],
    "backup howto.docx": [
        "Keeping photos safe\nCopy the camera folder to the black external drive on the first Sunday "
        "of each month. Keep a second copy at a relative's house."
    ],
    "sim.pdf": [
        "HelloTel prepaid plan\n20 GB of data and unlimited calls for RM 35. It renews every 30 "
        "days. Unused data is lost at the end of each period."
    ],
    "lost_phone.txt": [
        "Laporan polis\nTelefon bimbit berwarna biru hilang di pasar malam pada 8 November 2025, "
        "lebih kurang pukul 9 malam. Nombor laporan: CONTOH/4417/25."
    ],
    # Family, food and hobbies
    "invite.jpg": [
        "You are invited!\nAunt Example turns sixty\nSaturday 17 October, 7 pm\nThe Garden Hall, bring "
        "a photo of you together"
    ],
    "nenek.docx": [
        "Kuih lapis nenek\nCampurkan tepung beras, santan dan gula. Kukus selapis demi selapis, lima "
        "minit setiap satu. Biarkan sejuk sebelum dipotong."
    ],
    "soup.md": [
        "Pumpkin soup\n\nRoast the pumpkin first for more flavour. Blend with stock, ginger and a "
        "little cream. Freezes well for up to three months."
    ],
    "garden-log.txt": [
        "Planted basil and chillies on the balcony in April. The basil needs more shade. Something "
        "is eating the chilli leaves, probably snails."
    ],
    "futsal.pdf": [
        "Liga futsal komuniti\nPasukan kita bermain pada 6 Jun, pukul 8.30 malam, di Gelanggang "
        "Contoh. Pakai jersi merah. Yuran setiap pemain RM 15."
    ],
    "bookclub.docx": [
        "Reading group\nThis month we read a detective story set on a night train. We meet on the "
        "last Thursday at the corner cafe. Next month someone else picks the book."
    ],
    "dog.pdf": [
        "Happy Tails puppy class\nSix lessons on Saturday mornings. Bring small treats and a short "
        "lead. Your puppy must have finished its first injections.",
        "Homework\nPractise sit and stay for five minutes a day. Reward calm behaviour. Never shout, "
        "because it makes a young dog nervous.",
    ],
    "guitar.txt": [
        "Practice plan\nTen minutes of finger exercises, ten minutes of chord changes, then one song "
        "slowly. Change the strings every three months."
    ],
    "will_draft.pdf": [
        "Catatan keluarga\nGeran tanah di kampung disimpan di dalam peti besi. Kunci pendua ada pada "
        "abang sulung. Bincang semula selepas Hari Raya."
    ],
    "volunteer.docx": [
        "Beach clean-up day\nMeet at the north car park at 7.30 am on 21 June. Gloves and bags are "
        "provided. Wear closed shoes and bring your own water bottle."
    ],
}

_EXACT, _REWORDED, _LANGUAGE, _TYPO, _NONE = (
    "exact words",
    "reworded",
    "other language",
    "misspelled",
    "no answer",
)

QUESTIONS: list[Question] = [
    Question("5521-XK", "order_5521.pdf", 1, _EXACT),
    Question("BRW-300", "warranty card scan.png", 0, _EXACT),
    Question("Pulau Rekaan", "BK-88120.pdf", 1, _EXACT),
    Question("Quiet Dune", "paint.md", 0, _EXACT),
    Question("Pebble Fund", "shares.pdf", 1, _EXACT),
    Question("nombor laporan polis", "lost_phone.txt", 0, _EXACT, "4417"),
    Question("carbon dioxide", "notes_wk6.md", 0, _EXACT),
    Question("Technical Writing", "sem2.pdf", 1, _EXACT),
    Question("jersi merah", "futsal.pdf", 1, _EXACT),
    Question("how much do I put aside each month?", "20260301.pdf", 2, _REWORDED, "150"),
    Question("penalty for paying my card after the deadline", "CC_stmt.pdf", 1, _REWORDED, "12"),
    Question("how much do I pay every month for my car?", "doc1.docx", 0, _REWORDED, "612"),
    Question("what do I spend on food shopping", "budget FINAL v2 (use this one).md", 0, _REWORDED),
    Question("who has my extra key?", "keys.docx", 0, _REWORDED, "4B"),
    Question(
        "which days does the garbage truck come?", "hoa letter 7.pdf", 1, _REWORDED, "Tuesday"
    ),
    Question("how to repair a scratched floor", "xq22.pdf", 2, _REWORDED, "walnut"),
    Question("can I clean the wooden floor with steam?", "xq22.pdf", 1, _REWORDED),
    Question("when was the boiler fixed", "scan_a.pdf", 1, _REWORDED),
    Question("my dissertation idea", "Untitled document (12).docx", 0, _REWORDED),
    Question("how will my talk be graded?", "rubric.pdf", 1, _REWORDED, "40"),
    Question("how do plants make food", "notes_wk6.md", 0, _REWORDED),
    Question("why did more people become literate?", "history notes old.docx", 0, _REWORDED),
    Question("what time does my coffee shop job begin on Sunday?", "Offer.pdf", 2, _REWORDED, "10"),
    Question("letter from my old boss saying I am reliable", "ref letter.pdf", 1, _REWORDED),
    Question("am I allowed to work remotely?", "wfh.docx", 0, _REWORDED, "two"),
    Question("my résumé", "cv_new_NEW.docx", 0, _REWORDED),
    Question("glasses prescription", "eye.pdf", 1, _REWORDED, "2.25"),
    Question("exercises for my injured leg", "scan_b.pdf", 1, _REWORDED),
    Question("foods I must avoid", "allergy.docx", 0, _REWORDED, "peanut"),
    Question("why am I tired all the time", "sleep-log.md", 0, _REWORDED),
    Question("what time is my boat?", "BK-88120.pdf", 1, _REWORDED, "10.15"),
    Question("where am I staying at the seaside", "hotel thing.pdf", 1, _REWORDED, "Seabreeze"),
    Question("things to bring on holiday", "packing.txt", 0, _REWORDED),
    Question("documents needed to study abroad", "visa_info.docx", 0, _REWORDED),
    Question("somebody hit my car from behind", "accident.docx", 0, _REWORDED),
    Question("what is the latest bus home?", "train.md", 0, _REWORDED, "10.40"),
    Question("paper jam", "printer.txt", 0, _REWORDED),
    Question("how to save my pictures so I do not lose them", "backup howto.docx", 0, _REWORDED),
    Question("mobile internet package", "sim.pdf", 1, _REWORDED, "20"),
    Question("birthday party for my aunt", "invite.jpg", 0, _REWORDED, "17"),
    Question("training a young dog to stay", "dog.pdf", 2, _REWORDED),
    Question(
        "bila saya perlu bayar balik pinjaman belajar?", "ptptn-ish.txt", 0, _REWORDED, "enam"
    ),
    Question("resipi kuih tradisional", "nenek.docx", 0, _REWORDED),
    Question("when was the air conditioner last cleaned?", "aircond.txt", 0, _LANGUAGE, "11"),
    Question("termites in the house", "pest.pdf", 1, _LANGUAGE),
    Question("library book return date", "lib.txt", 0, _LANGUAGE, "19"),
    Question("robot competition certificate", "sijil.pdf", 1, _LANGUAGE),
    Question("mileage claim for client meeting", "claim-form-march.pdf", 1, _LANGUAGE, "410"),
    Question("what is my blood type?", "derma.pdf", 1, _LANGUAGE, "O"),
    Question("wisdom tooth aftercare", "gigi2.txt", 0, _LANGUAGE),
    Question("how much did the dining table cost", "IMG-0098.jpg", 0, _LANGUAGE, "749"),
    Question("renew my driving licence", "lesen.pdf", 1, _LANGUAGE, "30"),
    Question("where are the land ownership papers?", "will_draft.pdf", 1, _LANGUAGE),
    Question("jadual kelas semester kedua", "sem2.pdf", 1, _LANGUAGE),
    Question("alahan makanan", "allergy.docx", 0, _LANGUAGE),
    Question("cara membuat sup labu", "soup.md", 0, _LANGUAGE),
    Question("aktiviti membersihkan pantai", "volunteer.docx", 0, _LANGUAGE),
    Question("headphnes delivery date", "order_5521.pdf", 1, _TYPO),
    Question("coffe machine waranty", "warranty card scan.png", 0, _TYPO),
    Question("physioterapy knee", "scan_b.pdf", 1, _TYPO),
    Question("gitar practise", "guitar.txt", 0, _TYPO),
    # Some of these are close to a real document, but the answer is not there.
    Question("what is my Wi-Fi password?", None, 0, _NONE),
    Question("divorce papers", None, 0, _NONE),
    Question("how much does the swimming pool membership cost?", None, 0, _NONE),
    Question("instructions for the microwave", None, 0, _NONE),
    Question("my flight to London", None, 0, _NONE),
    Question("chemistry exam results", None, 0, _NONE),
    Question("cat vaccination record", None, 0, _NONE),
    Question("wedding photographer contract", None, 0, _NONE),
    Question("how to knit a scarf", None, 0, _NONE),
    Question("life insurance beneficiary", None, 0, _NONE),
    Question("electric scooter manual", None, 0, _NONE),
    Question("resit bayaran zakat", None, 0, _NONE),
    Question("jadual waktu solat", None, 0, _NONE),
    Question("surat beranak anak saya", None, 0, _NONE),
    Question("harga tiket konsert", None, 0, _NONE),
    Question("who is the prime minister?", None, 0, _NONE),
]
