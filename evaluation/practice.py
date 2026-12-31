"""Practice documents and questions, used to choose the model and settings.

Every person, company, number and address is invented.

Because the settings are tuned on these questions, scores on them look better
than real use would. The final score must come from separate, unseen questions.
"""

from typing import NamedTuple


class Question(NamedTuple):
    text: str
    answer: str | None  # the right file, or None if no file has the answer
    page: int
    kind: str  # exact words, reworded, other language, or no answer


# File name -> pages. Many topics are close to each other on purpose.
DOCUMENTS: dict[str, list[str]] = {
    "1234.pdf": [
        "Harbourlight Insurance\nDear Sam Example,\nThank you for choosing us. Your documents "
        "are on the next page.",
        "Certificate of motor insurance\nPolicy number: HL-MOTOR-20391\nYour car is covered from "
        "1 March 2026 to 28 February 2027. The excess for each claim is RM 400.",
    ],
    "doc_final2.pdf": [
        "Harbourlight Insurance\nHome contents policy HL-HOME-77120\nFurniture and electrical "
        "items are protected against fire, burst pipes and burglary up to RM 60,000."
    ],
    "IMG_8841.pdf": [
        "Skylark Travel Cover\nThis plan pays for lost suitcases, cancelled flights and emergency "
        "treatment abroad. Trip: Osaka, 4 to 15 October 2026. Reference SKY-55102."
    ],
    "untitled (3).pdf": [
        "Tenancy agreement for the flat at 12 Imaginary Road\nThe monthly rent is RM 1,200, due "
        "on the first day of each month.",
        "The tenant pays a deposit of RM 2,400, which is returned within 30 days of moving out if "
        "there is no damage. Either side must give two months of notice.",
        "Pets are not allowed without written permission. Quiet hours are from 11 pm to 7 am.",
    ],
    "scan0007.pdf": [
        "Bil Elektrik\nKepada Encik Contoh, jumlah bayaran elektrik bulan Mei ialah RM 128.40. "
        "Penggunaan: 312 kWh. Sila jelaskan sebelum 20 Jun 2026."
    ],
    "scan0008.pdf": [
        "Bil Air\nSyarikat Air Contoh. Penggunaan air bagi bulan April ialah 21 meter padu. "
        "Jumlah perlu dibayar: RM 17.85."
    ],
    "aaa.pdf": [
        "FibreFast monthly invoice\nHome broadband 300 Mbps: RM 119.00. Payment is taken "
        "automatically on the 12th. Contract ends in November 2027."
    ],
    "letter.pdf": [
        "Imaginary University\nWe are pleased to offer you a place on the Bachelor of Computer "
        "Science course starting in September 2026. Reply by 30 June to accept."
    ],
    "letter (1).pdf": [
        "Imaginary University Finance Office\nTuition for the first semester is RM 9,800. A late "
        "charge of RM 150 applies after 15 September."
    ],
    "letter (2).pdf": [
        "Imaginary University Scholarships\nYou have been awarded the Bright Futures bursary of "
        "RM 5,000 a year. You must keep an average grade of at least 3.5."
    ],
    "x7.pdf": [
        "Final examination timetable\nData Structures: 14 December, 9 am, Hall B.\nCalculus: 17 "
        "December, 2 pm, Hall A.\nBring your student card and arrive 20 minutes early."
    ],
    "keputusan.pdf": [
        "Slip keputusan peperiksaan\nMatematik: A\nBahasa Melayu: A-\nSejarah: B+\nPurata gred "
        "keseluruhan ialah 3.67."
    ],
    "form_b.pdf": [
        "Employment contract\nPosition: junior web developer at Paperboat Studio. Salary: RM 4,200 "
        "a month. The probation period lasts three months.",
        "Annual leave: 16 days a year. Sick leave needs a doctor's note after the second day.",
    ],
    "0626.pdf": [
        "Paperboat Studio payslip, June 2026\nBasic pay RM 4,200. Retirement fund RM 462. Tax "
        "RM 95. Amount transferred to your bank: RM 3,643."
    ],
    "resign draft.pdf": [
        "Dear Ms Placeholder,\nPlease accept this letter as notice that I am leaving my job as "
        "web developer. My last working day will be 31 August."
    ],
    "klinik.pdf": [
        "Klinik Gigi Senyum\nTemujanji: 9 Julai 2026, 10.30 pagi. Rawatan: tampalan dan cucian "
        "gigi. Bayaran anggaran RM 180."
    ],
    "r55.pdf": [
        "Blood test report\nCholesterol: 6.1 mmol/L, above the healthy range. Blood sugar: normal. "
        "Please see your doctor to discuss lowering your cholesterol."
    ],
    "card.pdf": [
        "Vaccination record\nTetanus booster: 3 May 2024. Influenza: 11 November 2025. Next "
        "tetanus dose due in 2034."
    ],
    "rx.pdf": [
        "Prescription\nAmoxicillin 500 mg, one capsule three times a day for seven days. Finish "
        "the whole course. Do not take it if you are allergic to penicillin."
    ],
    "manual_en.pdf": [
        "WhirlClean 7 washing machine\nError E20 means the water is not draining. Clean the filter "
        "behind the small door at the bottom front.",
        "Guarantee: repairs are free for 24 months from the date of purchase. Keep your receipt.",
    ],
    "router-notes.pdf": [
        "Setting up the wireless router\nHold the reset button for ten seconds, connect to the "
        "network called FibreFast-Setup and choose a new password."
    ],
    "receipt_88.pdf": [
        "TechNook receipt\nLaptop, 14 inch, serial NB-4471-K. Paid RM 3,299 by card on 2 February "
        "2026. Returns are accepted within 14 days."
    ],
    "book1.pdf": [
        "Sourdough bread\nMix flour, water and starter. Rest for 45 minutes. Fold four times, then "
        "leave overnight. Bake at 230 degrees until the crust is dark."
    ],
    "resipi mak.pdf": [
        "Rendang ayam\nTumis bawang, serai dan lengkuas. Masukkan ayam, santan dan kerisik. Masak "
        "dengan api perlahan selama dua jam sehingga kering."
    ],
    "plan.pdf": [
        "Weekly running plan\nMonday: rest. Tuesday: 5 km easy. Thursday: hill sprints. Sunday: 12 "
        "km slow. Aim to finish the half marathon in under two hours."
    ],
    "itinerary-v3.pdf": [
        "Osaka trip\nDay 1: arrive at Kansai airport at 8.15 am, flight QZ 118. Hotel Paper Crane, "
        "three nights.\nDay 4: train to Kyoto."
    ],
    "passport_renewal.pdf": [
        "How to renew a passport\nBring your old passport, identity card and RM 200. Processing "
        "usually takes one hour at the immigration office."
    ],
    "roadtax.pdf": [
        "Lesen Kenderaan Motor\nNo. pendaftaran: ABC 1234. Cukai jalan sah sehingga 27 Februari "
        "2027. Amaun: RM 90."
    ],
    "saman.pdf": [
        "Notis kesalahan lalu lintas\nKesalahan: meletak kereta di petak kuning. Kompaun RM 80 "
        "jika dibayar dalam tempoh 14 hari."
    ],
    "service_log.pdf": [
        "Garage record\n12 January 2026: engine oil and filter changed at 45,200 km. Front brake "
        "pads replaced. Next visit due at 55,000 km."
    ],
    "minutes_0412.pdf": [
        "Residents' meeting, 4 December\nThe lift will be repaired in January. The maintenance fee "
        "rises from RM 210 to RM 235. Visitor parking will be limited to one night."
    ],
    "kelab.pdf": [
        "Kelab Fotografi\nYuran keahlian tahunan ialah RM 30. Perjumpaan setiap Rabu malam di "
        "bilik seminar 2. Bawa kamera sendiri."
    ],
    "essay_v9.pdf": [
        "The effects of social media on sleep\nTeenagers who use their phones after 11 pm sleep 48 "
        "minutes less on average. This essay argues for a digital curfew."
    ],
    "todo_old.pdf": [
        "Moving house checklist\nBook the van. Tell the bank about the new address. Pack the "
        "kitchen last. Read the gas meter on the final day."
    ],
    "gym.pdf": [
        "IronLeaf Gym membership\nRM 99 a month. To cancel, write to us at least 30 days before "
        "the next billing date. Lockers cost extra."
    ],
    "warranty_phone.pdf": [
        "Phone repair quote\nReplacing the cracked screen costs RM 350 and takes two hours. Your "
        "data will not be deleted."
    ],
    "zakat.pdf": [
        "Resit bayaran zakat pendapatan\nTahun 2025. Jumlah: RM 620.00. Simpan resit ini untuk "
        "potongan cukai."
    ],
    "tax25.pdf": [
        "Income tax assessment for 2025\nTotal income RM 50,400. Tax already paid RM 1,140. You "
        "will be refunded RM 215 within 30 working days."
    ],
    "surat cuti.pdf": [
        "Permohonan cuti\nSaya ingin memohon cuti selama tiga hari mulai 5 Ogos kerana menghadiri "
        "majlis perkahwinan kakak saya di Kota Bharu."
    ],
    "cat.pdf": [
        "Paws Veterinary Clinic\nPatient: Biscuit, a three year old cat. Neutered on 8 April. Keep "
        "the cone on for ten days and avoid jumping."
    ],
}

_EXACT, _REWORDED, _LANGUAGE, _NONE = "exact words", "reworded", "other language", "no answer"

QUESTIONS: list[Question] = [
    Question("HL-MOTOR-20391", "1234.pdf", 2, _EXACT),
    Question("NB-4471-K", "receipt_88.pdf", 1, _EXACT),
    Question("Hotel Paper Crane", "itinerary-v3.pdf", 1, _EXACT),
    Question("bil elektrik bulan Mei", "scan0007.pdf", 1, _EXACT),
    Question("error E20", "manual_en.pdf", 1, _EXACT),
    Question("yuran keahlian", "kelab.pdf", 1, _EXACT),
    Question("amoxicillin", "rx.pdf", 1, _EXACT),
    Question("maintenance fee", "minutes_0412.pdf", 1, _EXACT),
    Question("where is my car cover?", "1234.pdf", 2, _REWORDED),
    Question("am I protected if someone steals my TV?", "doc_final2.pdf", 1, _REWORDED),
    Question("what happens if the airline loses my luggage", "IMG_8841.pdf", 1, _REWORDED),
    Question(
        "how much money do I get back when I leave the apartment", "untitled (3).pdf", 2, _REWORDED
    ),
    Question("can I keep a dog in the apartment", "untitled (3).pdf", 3, _REWORDED),
    Question("internet bill", "aaa.pdf", 1, _REWORDED),
    Question("did I get accepted to study programming", "letter.pdf", 1, _REWORDED),
    Question("how much are my school fees", "letter (1).pdf", 1, _REWORDED),
    Question("free money for students with good marks", "letter (2).pdf", 1, _REWORDED),
    Question("when are my exams", "x7.pdf", 1, _REWORDED),
    Question("how many holidays do I get at work", "form_b.pdf", 2, _REWORDED),
    Question("my take-home wage", "0626.pdf", 1, _REWORDED),
    Question("quitting my job", "resign draft.pdf", 1, _REWORDED),
    Question("is my fat level too high", "r55.pdf", 1, _REWORDED),
    Question("when did I get my flu jab", "card.pdf", 1, _REWORDED),
    Question("antibiotics instructions", "rx.pdf", 1, _REWORDED),
    Question("washer will not empty", "manual_en.pdf", 1, _REWORDED),
    Question("change the wifi password", "router-notes.pdf", 1, _REWORDED),
    Question("proof I bought my computer", "receipt_88.pdf", 1, _REWORDED),
    Question("when was my vehicle last serviced", "service_log.pdf", 1, _REWORDED),
    Question("stop paying for the fitness club", "gym.pdf", 1, _REWORDED),
    Question("money the government owes me", "tax25.pdf", 1, _REWORDED),
    Question("looking after my pet following surgery", "cat.pdf", 1, _REWORDED),
    Question("jogging schedule", "plan.pdf", 1, _REWORDED),
    Question("denda letak kereta", "saman.pdf", 1, _REWORDED),
    Question("cara masak kari ayam kering", "resipi mak.pdf", 1, _REWORDED),
    Question("water bill", "scan0008.pdf", 1, _LANGUAGE),
    Question("dentist appointment", "klinik.pdf", 1, _LANGUAGE),
    Question("electricity payment", "scan0007.pdf", 1, _LANGUAGE),
    Question("parking fine", "saman.pdf", 1, _LANGUAGE),
    Question("my exam results", "keputusan.pdf", 1, _LANGUAGE),
    Question("time off for my sister's wedding", "surat cuti.pdf", 1, _LANGUAGE),
    Question("insurans kereta saya", "1234.pdf", 2, _LANGUAGE),
    Question("sewa rumah sebulan berapa", "untitled (3).pdf", 1, _LANGUAGE),
    Question("cara memperbaharui pasport", "passport_renewal.pdf", 1, _LANGUAGE),
    Question("gaji bersih bulan Jun", "0626.pdf", 1, _LANGUAGE),
    Question("keputusan ujian darah", "r55.pdf", 1, _LANGUAGE),
    Question("jadual peperiksaan akhir", "x7.pdf", 1, _LANGUAGE),
    Question("birth certificate", None, 0, _NONE),
    Question("how do I fix my motorcycle chain", None, 0, _NONE),
    Question("mortgage interest rate", None, 0, _NONE),
    Question("piano lesson times", None, 0, _NONE),
    Question("who won the football match", None, 0, _NONE),
    Question("my will and inheritance", None, 0, _NONE),
    Question("solar panel installation", None, 0, _NONE),
    Question("chocolate cake recipe", None, 0, _NONE),
    Question("sijil nikah", None, 0, _NONE),
    Question("harga emas hari ini", None, 0, _NONE),
    Question("cara menanam cili", None, 0, _NONE),
    Question("electric guitar chords", None, 0, _NONE),
]
