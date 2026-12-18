const $ = s => document.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const money = n => n.toLocaleString("en-US") + " UZS";
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} }
};
function toast(msg) {
  let t = $("#toast");
  if (!t) { t = document.createElement("div"); t.id = "toast"; }
  (document.querySelector("dialog[open]") || document.body).append(t);
  t.textContent = translateSentence(msg); t.hidden = false;
  clearTimeout(t._h); t._h = setTimeout(() => t.hidden = true, 4000);
}
async function api(url, method = "GET", body) {
  const headers = {};
  if (body) headers["Content-Type"] = "application/json";
  let r;
  try { r = await fetch(url, {method, headers, body: body && JSON.stringify(body)}); }
  catch { throw Object.assign(new Error("No connection to the restaurant server"), {status: 0}); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const msg = typeof data.detail === "string" ? data.detail : "Please check the values you entered";
    throw Object.assign(new Error(msg), {status: r.status});
  }
  return data;
}
const translations = {
  uz: {
    "Kitchen": "Oshxona", "Cashier": "Kassa", "Admin": "Boshqaruv",
    "Menu": "Menyu", "Noodles": "Noodlelar", "Sides": "Garnirlar", "Drinks": "Ichimliklar", "Fried food": "Qovurilgan taomlar",
    "Classic Beef Noodle Soup": "Mol go'shti noodle sho'rvasi",
    "Clear beef broth, sliced beef, radish, chili oil": "Shaffof mol go'shti bulyoni, maydalangan mol go'shti, turp, chili moyi",
    "Dry Mixed Beef Noodles": "Mol go'shtli quruq noodle",
    "Hand-pulled noodles with braised beef sauce": "Qo'lda tortilgan noodle va mol go'shti sousi",
    "Sliced Braised Beef": "Tug'ralgan mol go'shti",
    "Cold sliced beef": "Sovuq mol go'shti bo'laklari",
    "Cucumber Salad": "Bodring salati",
    "Garlic and vinegar": "Sarimsoq va sirka",
    "Green Tea": "Ko'k choy",
    "Cola 0.5L": "Coca-Cola 0.5L",
    "chess": "Pishloq",
    "extra suprise": "qo'shimcha sovg'a",
    "Noodle width": "Noodle qalinligi", "Thin": "Ingichka", "Regular": "Oddiy", "Wide": "Keng",
    "Spice": "Achchiqlik", "No chili": "Chilisiz", "Mild": "Yengil achchiq", "Hot": "Achchiq",
    "Extras": "Qo'shimchalar", "Extra beef": "Qo'shimcha mol go'shti", "Egg": "Tuxum", "No coriander": "Kashnichsiz",
    "Temperature": "Harorat", "Cold": "Sovuq",
    "So your friends know who ordered": "Do‘stlaringiz kim buyurtma berganini bilishi uchun",
    "Removed dish": "O'chirilgan taom", "No longer on the menu": "Menuda endi yo'q",
    "Options changed, add it again": "Tanlovlar o'zgardi, qayta qo'shing",
    "Not available now": "Hozir mavjud emas", "Checking payment": "To'lov tekshirilmoqda",
    "Pay now": "Hozir to'lash", "Cancel order": "Buyurtmani bekor qilish",
    "Table order, paid by ": "Stol buyurtmasi, to'lovchi ",
    "Please collect it at the counter.": "Iltimos, peshtaxtadan oling.",
    "Your food is being brought to your table.": "Taomingiz stolga olib kelinmoqda.",
    "Collect at the counter": "Peshtaxtadan oling", "In-table service": "Stolda xizmat",
    "Pick up at the counter": "Peshtaxtadan olib ketish", "Eat at my table": "Stolda yeyish",
    "I will collect it at the counter": "Taomni peshtaxtadan olaman",
    "Your food will be brought to your table.": "Taomingiz stolga olib kelinadi.",
    "Collect your food at the counter": "Taomingizni peshtaxtadan oling",
    "Orders": "Buyurtmalar", "My order": "Mening buyurtmam",
    "Table order": "Stol buyurtmasi", "Table order (everyone)": "Stol buyurtmasi (hamma)",
    "Only your dishes. You pay for yourself.": "Faqat sizning taomlaringiz. Siz o'zingiz to'laysiz.",
    "Everyone at this table can add dishes. One person pays for all.": "Bu stoldagi hamma taom qo'shishi mumkin. Bir kishi barchasi uchun to'laydi.",
    "Remove": "O'chirish", "Nothing here yet.": "Bu yerda hali hech narsa yo'q.",
    "I will collect it at the counter": "Peshtaxtadan olaman",
    "Eat at my table": "Stolda yeyaman",
    "Collect your food at the counter with your number.": "Raqamingiz bilan taomni peshtaxtadan oling.",
    "demo": "demo", "Add to my order": "Mening buyurtmamga qo'shish",
    "Add to table order": "Stol buyurtmasiga qo'shish",
    "Added to your order": "Buyurtmangizga qo'shildi",
    "Added to the table order": "Stol buyurtmasiga qo'shildi",
    "Pay for your order": "Buyurtmangizni to'lang", "Your order number": "Buyurtma raqamingiz",
    "Amount to pay": "To'lov summasi", "Open": "Ochish",
    "Best on a phone: opens the app directly": "Telefonda qulay: ilovani bevosita ochadi",
    "Paying on this phone?": "Bu telefondan to'lmoqchimisiz?",
    "Save the QR": "QR kodni saqlash",
    "Pay exactly": "Aniq shu summani to'lang",
    "In the payment comment write": "To'lov izohiga yozing",
    "Come back here and tap": "Bu yerga qayting va bosing",
    "Pay exactly 40000 UZS.": "Aniq 40000 UZS to'lang.",
    "In the payment comment write Order": "To'lov izohiga Buyurtma",
    "Come back here and tap I have paid": "Bu yerga qayting va Men to'ladim tugmasini bosing",
    "Choose File": "Faylni tanlash", "No file chosen": "Fayl tanlanmagan",
    "Scan the restaurant QR code with Payme, Click, or Milliy Bank, pay the displayed total, and confirm here.": "Restoran QR kodini Payme, Click yoki Milliy Bank orqali skanerlang, ko'rsatilgan summani to'lang va shu yerda tasdiqlang.",
    "Payme / Click / Milliy Bank": "Payme / Click / Milliy Bank",
    "Paying on this phone?": "Bu telefonda to'lmoqchimisiz?",
    "then choose \"scan from gallery\" in": "keyin ilovada \"galereyadan skanerlash\"ni tanlang",
    "Uploading receipt...": "Chek yuklanmoqda...",
    "The receipt must be smaller than 5 MB": "Chek hajmi 5 MB dan kichik bo'lishi kerak",
    "Receipt upload failed": "Chekni yuklab bo'lmadi",
    "Thank you. The cashier is checking your payment.": "Rahmat. Kassir to'lovingizni tekshirmoqda.",
    "Cancel this order? Only do this if you have NOT paid.": "Bu buyurtma bekor qilinsinmi? Faqat to'lov qilmagan bo'lsangiz bekor qiling.",
    "Order cancelled": "Buyurtma bekor qilindi", "Paid. Your number is": "To'landi. Sizning raqamingiz",
    "Please type your name first": "Avval ismingizni kiriting",
    "Remaining stock": "Qoldiq", "Remaining stock": "Qoldiq",
    "Turn off a dish when you are not making it. Set the remaining stock or leave it unlimited.": "Taom tayyorlanmayotgan bo'lsa, uni o'chiring. Qoldiqni belgilang yoki cheksiz qoldiring.",
    "NEW PAID": "YANGI TO'LANGAN", "table order": "stol buyurtmasi",
    "WAITER": "OFITSIANT", "COUNTER PICKUP": "PESHTAXTADAN OLISH",
    "Start cooking": "Pishirishni boshlash", "Mark ready": "Tayyor deb belgilash",
    "Picked up": "Olindi", "Served": "Stolga olib kelindi",
    "Cancel": "Bekor qilish", "Turn off": "O'chirish", "Turn on": "Yoqish",
    "Unlimited stock": "Cheksiz qoldiq", "Stock": "Qoldiq",
    "Remaining stock": "Qoldiq", "New": "Yangi", "Cooking": "Pishirilmoqda", "Ready": "Tayyor",
    "Cancel this paid order? The customer must be refunded.": "Bu to'langan buyurtma bekor qilinsinmi? Mijozga pul qaytarilishi kerak.",
    "New order": "Yangi buyurtma", "Payment to check": "Tekshiriladigan to'lov",
    "ordered": "buyurtma bergan", "Reference": "Ma'lumot raqami",
    "Customer says they paid.": "Mijoz to'laganini aytdi.",
    "Not paid yet (cancelled automatically after 30 minutes)": "Hali to'lanmagan (30 daqiqadan keyin avtomatik bekor qilinadi)",
    "Open payment PDF": "To'lov PDF faylini ochish", "Payment receipt screenshot": "To'lov skrinshoti",
    "No receipt uploaded": "Chek yuklanmagan", "item(s)": "ta element",
    "Money received: send to kitchen": "Pul kelgan: oshxonaga yuborish",
    "Not received": "Pul kelmagan", "Waiting for payment": "To'lov kutilmoqda",
    "Confirmed today": "Bugun tasdiqlangan", "Nothing to check.": "Tekshirish uchun hech narsa yo'q.",
    "None yet.": "Hali yo'q.", "Open": "Ochish",
    "Enter": "Kirish", "PIN": "PIN", "Orders": "Buyurtmalar",
    "Dish availability": "Taom mavjudligi", "New": "Yangi", "Cooking": "Pishirilmoqda",
    "Ready": "Tayyor", "Turn off": "O'chirish", "Turn on": "Yoqish",
    "Available": "Mavjud", "Not available": "Mavjud emas", "Stock": "Qoldiq",
    "Save": "Saqlash", "Cancel": "Bekor qilish", "Your name": "Ismingiz",
    "Settings": "Sozlamalar", "Menu": "Menyu", "Tables and QR": "Stollar va QR",
    "Today's sales": "Bugungi savdo", "Add dish": "Taom qo'shish",
    "Edit": "Tahrirlash", "Delete": "O'chirish",
    "Waiting for payment": "To'lov kutilmoqda", "Waiting for the cook": "Oshpaz kutilmoqda",
    "Completed": "Bajarildi", "Cancelled": "Bekor qilindi", "Pay": "To'lash",
    "Add": "Qo'shish", "All": "Barchasi", "Quantity": "Miqdor",
    "My order": "Mening buyurtmam", "Table order": "Stol buyurtmasi",
    "Place order and pay": "Buyurtma berish va to'lash", "I have paid": "To'lov qildim",
    "New table number": "Yangi stol raqami", "Add": "Qo'shish",
    "Settings": "Sozlamalar", "Restaurant name": "Restoran nomi",
    "Service mode": "Xizmat turi", "Counter pickup only": "Faqat peshtaxta orqali olish",
    "In-table service only": "Faqat stolga xizmat", "Both (customer chooses)": "Ikkalasi (mijoz tanlaydi)",
    "Public address (leave empty to use this website's address)": "Ochiq manzil (shu saytning manzilidan foydalanish uchun bo'sh qoldiring)",
    "Payment": "To'lov", "Payment mode": "To'lov rejimi",
    "Demo payment (always succeeds)": "Demo to'lov (doimo muvaffaqiyatli)",
    "Restaurant's own Payme / Click / bank QR (cashier confirms)": "Restoranning Payme / Click / bank QR kodi (kassir tasdiqlaydi)",
    "Payment app name": "To'lov ilovasi nomi", "Payme, Click, Milliy Bank": "Payme, Click, Milliy Bank",
    "Restaurant's payment QR": "Restoran to'lov QR kodi", "Upload QR photo": "QR fotosini yuklash",
    "Change QR photo": "QR fotosini almashtirish", "Remove": "O'chirish",
    "Payment link inside the QR (optional)": "QR ichidagi to'lov havolasi (ixtiyoriy)",
    "Extra payment instructions": "Qo'shimcha to'lov ko'rsatmalari",
    "Scan your QR with the phone camera and copy the link it shows. Customers ordering on a phone tap it to open the payment app directly.": "QR kodni telefon kamerasi bilan skanerlang va ko'rsatilgan havolani nusxalang. Buyurtma beruvchi telefon orqali to'g'ridan-to'g'ri to'lov ilovasini ochadi.",
    "PINs": "PIN kodlar", "Kitchen PIN": "Oshxona PIN kodi",
    "Cashier PIN": "Kassir PIN kodi", "Admin PIN": "Administrator PIN kodi",
    "Save settings": "Sozlamalarni saqlash", "Tables and QR": "Stollar va QR",
    "Today's sales": "Bugungi savdolar", "Add dish": "Taom qo'shish",
    "Export menu": "Menuni eksport qilish", "Import menu": "Menuni import qilish",
    "New table number": "Yangi stol raqami", "Print": "Chop etish",
    "Scan to order and pay": "Buyurtma berish va to'lash uchun skanerlang",
    "paid orders today": "bugungi to'langan buyurtmalar",
    "Waiting for payment": "To'lov kutilmoqda", "Waiting for the cook": "Oshpaz kutilmoqda",
    "Pick up at the counter": "Peshtaxtadan olib ketish", "Eat at my table": "Stolda yeyish",
    "How do you want your food?": "Taomingizni qanday olasiz?",
    "Nothing here yet.": "Bu yerda hali hech narsa yo'q.",
    "My order": "Mening buyurtmam", "Table order": "Stol buyurtmasi",
    "Table order (everyone)": "Stol buyurtmasi (hamma)",
    "Only your dishes. You pay for yourself.": "Faqat sizning taomlaringiz. Siz o'zingiz to'laysiz.",
    "Everyone at this table can add dishes. One person pays for all.": "Bu stoldagi hamma taom qo'shishi mumkin. Bir kishi barchasi uchun to'laydi.",
    "Remove": "O'chirish", "Orders": "Buyurtmalar",
    "Place order and pay": "Buyurtma berish va to'lash", "Pay": "To'lash",
    "Pay for your order": "Buyurtmangizni to'lang", "Your order number": "Buyurtma raqamingiz",
    "Amount to pay": "To'lov summasi", "Open": "Ochish",
    "Receipt or transaction number (optional)": "Chek yoki tranzaksiya raqami (ixtiyoriy)",
    "Payment screenshot or PDF (recommended)": "To'lov skrinshoti yoki PDF (tavsiya etiladi)",
    "I have paid": "Men to'ladim", "Cancel order": "Buyurtmani bekor qilish",
    "Checking your payment. The kitchen starts as soon as the cashier confirms it.": "To'lovingiz tekshirilmoqda. Kassir tasdiqlagandan so'ng oshxona ish boshlaydi.",
    "Not available now": "Hozir mavjud emas", "Sold out": "Tugagan",
    "Add": "Qo'shish", "All": "Barchasi", "Name": "Ism",
    "Note for the cook": "Oshpaz uchun izoh", "Quantity": "Miqdor",
    "Please type your name first": "Avval ismingizni kiriting",
    "Please check the values you entered": "Kiritilgan qiymatlarni tekshiring",
    "No connection to the restaurant server": "Restoran serveriga ulanib bo'lmadi",
    "Start cooking": "Pishirishni boshlash", "Mark ready": "Tayyor deb belgilash",
    "Picked up": "Olindi", "Served": "Stolga olib kelindi",
    "Cancel": "Bekor qilish", "Turn off": "Yoqmaslik", "Turn on": "Yoqish",
    "Counter pickup": "Peshtaxtadan olish", "COUNTER PICKUP": "PESHTAXTADAN OLISH",
    "WAITER": "OFITSIANT", "New": "Yangi", "Cooking": "Pishirilmoqda",
    "Ready": "Tayyor", "Completed": "Bajarildi", "Cancelled": "Bekor qilindi",
    "Available": "Mavjud", "Not available": "Mavjud emas",
    "Unlimited stock": "Cheksiz qoldiq", "Stock": "Qoldiq",
    "Open your Payme / Click / bank business app next to this screen. Find the payment with the same amount and \"Order N\" in the comment, then confirm it. The kitchen only gets the order after you confirm.": "Bu ekranda Payme / Click / bank biznes ilovasini oching. Izohda bir xil summa va \"Buyurtma N\" bor to'lovni toping va tasdiqlang. Oshxonaga faqat tasdiqlangan buyurtmalar keladi.",
    "Waiting for payment (": "To'lov kutilmoqda (", "Confirmed today": "Bugun tasdiqlangan",
    "Money received: send to kitchen": "Pul kelgan: oshxonaga yuborish",
    "Not received": "Pul kelmagan", "Customer says they paid.": "Mijoz to'laganini aytdi.",
    "No receipt uploaded": "Chek yuklanmagan", "item(s)": "ta element",
    "Note:": "Izoh:", "Table": "Stol", "by": "kimdan",
    "left": "qoldi", "ordered": "buyurtma qildi",
    "Collect at the counter": "Peshtaxtadan oling",
    "In-table service": "Stolda xizmat", "for": "uchun",
    "Min": "Minimal", "Remove it": "O'chiring"
  },
  ru: {
    "Kitchen": "Кухня", "Cashier": "Кассир", "Admin": "Админ",
    "Menu": "Меню", "Noodles": "Лапша", "Sides": "Закуски", "Drinks": "Напитки", "Fried food": "Жареные блюда",
    "Classic Beef Noodle Soup": "Классический суп с говядиной и лапшой",
    "Clear beef broth, sliced beef, radish, chili oil": "Прозрачный бульон с говядиной, редькой и острым маслом",
    "Dry Mixed Beef Noodles": "Сухая лапша с говядиной",
    "Hand-pulled noodles with braised beef sauce": "Ручная лапша с соусом из тушёной говядины",
    "Sliced Braised Beef": "Нарезанная тушёная говядина",
    "Cold sliced beef": "Холодная нарезанная говядина",
    "Cucumber Salad": "Салат из огурцов",
    "Garlic and vinegar": "Чеснок и уксус",
    "Green Tea": "Зелёный чай",
    "Cola 0.5L": "Кола 0.5 л",
    "chess": "сыр",
    "extra suprise": "дополнительный сюрприз",
    "Noodle width": "Толщина лапши", "Thin": "Тонкая", "Regular": "Обычная", "Wide": "Широкая",
    "Spice": "Острота", "No chili": "Без чили", "Mild": "Слабая острота", "Hot": "Острое",
    "Extras": "Дополнительно", "Extra beef": "Дополнительная говядина", "Egg": "Яйцо", "No coriander": "Без кинзы",
    "Temperature": "Температура", "Cold": "Холодный",
    "So your friends know who ordered": "Чтобы друзья знали, кто сделал заказ",
    "Removed dish": "Удалённое блюдо", "No longer on the menu": "Больше нет в меню",
    "Options changed, add it again": "Варианты изменились, добавьте блюдо снова",
    "Not available now": "Сейчас недоступно", "Checking payment": "Проверяется оплата",
    "Pay now": "Оплатить сейчас", "Cancel order": "Отменить заказ",
    "Table order, paid by ": "Заказ со стола, оплатит ",
    "Please collect it at the counter.": "Заберите заказ у стойки.",
    "Your food is being brought to your table.": "Ваш заказ принесут к столу.",
    "Collect at the counter": "Забрать у стойки", "In-table service": "Обслуживание за столом",
    "Pick up at the counter": "Забрать у стойки", "Eat at my table": "Есть за столом",
    "I will collect it at the counter": "Я заберу у стойки",
    "Your food will be brought to your table.": "Ваш заказ принесут к столу.",
    "Collect your food at the counter": "Заберите ваш заказ у стойки",
    "Orders": "Заказы", "My order": "Мой заказ", "Table order": "Заказ со стола",
    "Table order (everyone)": "Заказ со стола (для всех)",
    "Only your dishes. You pay for yourself.": "Только ваши блюда. Вы платите сами.",
    "Everyone at this table can add dishes. One person pays for all.": "Все за этим столом могут добавить блюда. Один человек оплачивает всё.",
    "Remove": "Удалить", "Nothing here yet.": "Здесь пока ничего нет.",
    "Collect your food at the counter with your number.": "Заберите заказ у стойки по номеру.",
    "demo": "демо", "Add to my order": "Добавить в мой заказ",
    "Add to table order": "Добавить к общему заказу",
    "Added to your order": "Добавлено в ваш заказ",
    "Added to the table order": "Добавлено к общему заказу",
    "Pay for your order": "Оплатите ваш заказ", "Your order number": "Номер вашего заказа",
    "Amount to pay": "Сумма к оплате", "Open": "Открыть",
    "Best on a phone: opens the app directly": "На телефоне удобно: приложение откроется напрямую",
    "Paying on this phone?": "Оплачиваете с этого телефона?",
    "Save the QR": "Сохранить QR", "Pay exactly": "Оплатите ровно",
    "In the payment comment write": "В комментарии к оплате укажите",
    "Come back here and tap": "Вернитесь сюда и нажмите",
    "Choose File": "Выбрать файл", "No file chosen": "Файл не выбран",
    "Scan the restaurant QR code with Payme, Click, or Milliy Bank, pay the displayed total, and confirm here.": "Отсканируйте QR-код ресторана через Payme, Click или Milliy Bank, оплатите указанную сумму и подтвердите здесь.",
    "Payme / Click / Milliy Bank": "Payme / Click / Milliy Bank",
    "then choose \"scan from gallery\" in": "затем выберите «сканировать из галереи» в",
    "Uploading receipt...": "Загрузка чека...",
    "The receipt must be smaller than 5 MB": "Размер чека должен быть меньше 5 МБ",
    "Receipt upload failed": "Не удалось загрузить чек",
    "Thank you. The cashier is checking your payment.": "Спасибо. Кассир проверяет вашу оплату.",
    "Cancel this order? Only do this if you have NOT paid.": "Отменить этот заказ? Делайте это только если ещё не оплачивали.",
    "Order cancelled": "Заказ отменён", "Paid. Your number is": "Оплачено. Ваш номер",
    "Please type your name first": "Сначала введите ваше имя",
    "Turn off a dish when you are not making it. Set the remaining stock or leave it unlimited.": "Выключите блюдо, если оно не готовится. Укажите остаток или оставьте без ограничения.",
    "table order": "заказ со стола", "WAITER": "ОФИЦИАНТ",
    "COUNTER PICKUP": "САМОВЫВОЗ", "Start cooking": "Начать готовить",
    "Mark ready": "Отметить готовым", "Picked up": "Выдано", "Served": "Подано",
    "Cancel": "Отмена", "Turn off": "Выключить", "Turn on": "Включить",
    "Unlimited stock": "Без ограничения", "Stock": "Остаток",
    "Remaining stock": "Остаток", "New": "Новые", "Cooking": "Готовятся", "Ready": "Готово",
    "Cancel this paid order? The customer must be refunded.": "Отменить этот оплаченный заказ? Клиенту нужно вернуть деньги.",
    "New order": "Новый заказ", "Payment to check": "Оплата для проверки",
    "ordered": "заказал", "Reference": "Ссылка",
    "Customer says they paid.": "Клиент сообщает, что оплатил.",
    "Not paid yet (cancelled automatically after 30 minutes)": "Ещё не оплачено (автоматически отменяется через 30 минут)",
    "Open payment PDF": "Открыть PDF оплаты", "Payment receipt screenshot": "Скриншот оплаты",
    "No receipt uploaded": "Чек не загружен", "item(s)": "поз.",
    "Money received: send to kitchen": "Оплата получена: отправить на кухню",
    "Not received": "Оплата не получена", "Waiting for payment": "Ожидание оплаты",
    "Confirmed today": "Подтверждено сегодня", "Nothing to check.": "Нечего проверять.",
    "None yet.": "Пока нет.",
    "Enter": "Войти", "PIN": "PIN", "Orders": "Заказы",
    "Dish availability": "Наличие блюд", "New": "Новые", "Cooking": "Готовятся",
    "Ready": "Готово", "Turn off": "Выключить", "Turn on": "Включить",
    "Available": "Есть", "Not available": "Нет в наличии", "Stock": "Остаток",
    "Save": "Сохранить", "Cancel": "Отмена", "Your name": "Ваше имя",
    "Settings": "Настройки", "Menu": "Меню", "Tables and QR": "Столы и QR",
    "Today's sales": "Продажи за сегодня", "Add dish": "Добавить блюдо",
    "Edit": "Изменить", "Delete": "Удалить",
    "Waiting for payment": "Ожидание оплаты", "Waiting for the cook": "Ожидание повара",
    "Completed": "Завершено", "Cancelled": "Отменено", "Pay": "Оплатить",
    "Add": "Добавить", "All": "Все", "Quantity": "Количество",
    "My order": "Мой заказ", "Table order": "Заказ со стола",
    "Place order and pay": "Оформить и оплатить", "I have paid": "Я оплатил",
    "New table number": "Номер нового стола",
    "Restaurant name": "Название ресторана", "Service mode": "Режим обслуживания",
    "Counter pickup only": "Только самовывоз", "In-table service only": "Только обслуживание за столом",
    "Both (customer chooses)": "Оба варианта (выбирает клиент)",
    "Public address (leave empty to use this website's address)": "Публичный адрес (оставьте пустым, чтобы использовать адрес этого сайта)",
    "Payment": "Оплата", "Payment mode": "Режим оплаты",
    "Demo payment (always succeeds)": "Демо-оплата (всегда успешна)",
    "Restaurant's own Payme / Click / bank QR (cashier confirms)": "QR ресторана Payme / Click / банка (подтверждает кассир)",
    "Payment app name": "Название приложения для оплаты", "Payme, Click, Milliy Bank": "Payme, Click, Milliy Bank",
    "Restaurant's payment QR": "QR-код для оплаты ресторана", "Upload QR photo": "Загрузить фото QR",
    "Change QR photo": "Изменить фото QR", "Remove": "Удалить",
    "Payment link inside the QR (optional)": "Ссылка для оплаты внутри QR (необязательно)",
    "Extra payment instructions": "Дополнительные инструкции по оплате",
    "Scan your QR with the phone camera and copy the link it shows. Customers ordering on a phone tap it to open the payment app directly.": "Отсканируйте QR камерой телефона и скопируйте отображённую ссылку. Клиенты смогут открыть приложение для оплаты напрямую.",
    "PINs": "PIN-коды", "Kitchen PIN": "PIN кухни",
    "Cashier PIN": "PIN кассира", "Admin PIN": "PIN администратора",
    "Save settings": "Сохранить настройки", "Export menu": "Экспорт меню",
    "Import menu": "Импорт меню", "Print": "Печать",
    "Scan to order and pay": "Сканируйте для заказа и оплаты",
    "paid orders today": "оплаченных заказов сегодня",
    "Pick up at the counter": "Забрать у стойки", "Eat at my table": "Есть за столом",
    "How do you want your food?": "Как вы хотите получить заказ?",
    "Nothing here yet.": "Здесь пока ничего нет.",
    "Table order (everyone)": "Заказ со стола (для всех)",
    "Only your dishes. You pay for yourself.": "Только ваши блюда. Оплачиваете только их.",
    "Everyone at this table can add dishes. One person pays for all.": "Все за этим столом могут добавить блюда. Один человек оплачивает всё.",
    "Remove": "Удалить", "Pay for your order": "Оплатите ваш заказ",
    "Your order number": "Номер вашего заказа", "Amount to pay": "Сумма к оплате",
    "Open": "Открыть",
    "Receipt or transaction number (optional)": "Номер чека или транзакции (необязательно)",
    "Payment screenshot or PDF (recommended)": "Скриншот оплаты или PDF (рекомендуется)",
    "Cancel order": "Отменить заказ",
    "Checking your payment. The kitchen starts as soon as the cashier confirms it.": "Проверяется ваш платеж. Кухня начнет после подтверждения кассира.",
    "Sold out": "Распродано", "Name": "Имя",
    "Note for the cook": "Комментарий для кухни", "Please type your name first": "Сначала введите ваше имя",
    "Please check the values you entered": "Проверьте введенные значения",
    "No connection to the restaurant server": "Нет подключения к серверу ресторана",
    "Start cooking": "Начать готовить", "Mark ready": "Отметить готовым",
    "Picked up": "Выдано", "Served": "Подано",
    "Counter pickup": "Самовывоз", "COUNTER PICKUP": "САМОВЫВОЗ",
    "WAITER": "ОФИЦИАНТ", "Unlimited stock": "Без ограничения",
    "Open your Payme / Click / bank business app next to this screen. Find the payment with the same amount and \"Order N\" in the comment, then confirm it. The kitchen only gets the order after you confirm.": "Откройте рядом приложение Payme / Click / банка. Найдите платеж с нужной суммой и \"Заказ N\" в комментарии, затем подтвердите его. Кухня получает заказ только после подтверждения.",
    "Waiting for payment (": "Ожидание оплаты (", "Confirmed today": "Подтверждено сегодня",
    "Money received: send to kitchen": "Оплата получена: отправить на кухню",
    "Not received": "Оплата не получена", "Customer says they paid.": "Клиент сообщает, что оплатил.",
    "No receipt uploaded": "Чек не загружен", "item(s)": "поз.",
    "Note:": "Примечание:", "Table": "Стол", "by": "от",
    "left": "осталось", "ordered": "заказал",
    "Collect at the counter": "Забрать у стойки",
    "In-table service": "Обслуживание за столом", "for": "для"
  }
};

Object.assign(translations.uz, {
  "Sign in": "Kirish", "Phone number": "Telefon raqami", "Password": "Parol",
  "Managers, cashiers, kitchen staff and platform administrators all sign in here.": "Menejerlar, kassirlar, oshxona xodimlari va platforma administratorlari shu yerdan kiradi.",
  "New restaurant?": "Yangi restoran?", "Register your restaurant": "Restoranni ro'yxatdan o'tkazing",
  "Manager": "Menejer", "Platform administrator": "Platforma administratori",
  "Change password": "Parolni o'zgartirish", "Sign out": "Chiqish", "Password changed": "Parol o'zgartirildi",
  "Current password": "Joriy parol", "New password (at least 12 characters)": "Yangi parol (kamida 12 belgi)",
  "Staff": "Xodimlar", "Add a staff account": "Xodim hisobini qo'shish", "Name": "Ism",
  "Phone number (they sign in with it)": "Telefon raqami (u bilan kiradi)", "Role": "Rol",
  "Cashier: confirms payments": "Kassir: to'lovlarni tasdiqlaydi",
  "Kitchen: cooks orders and sets dish availability": "Oshxona: buyurtmalarni tayyorlaydi va taom mavjudligini belgilaydi",
  "Password (at least 12 characters)": "Parol (kamida 12 belgi)", "Add staff account": "Xodim hisobini qo'shish",
  "Active": "Faol", "Deactivated": "O'chirilgan", "(you)": "(siz)",
  "Deactivate": "O'chirish", "Activate": "Yoqish", "Reset password": "Parolni tiklash",
  "Delete": "O'chirish", "Staff account added": "Xodim hisobi qo'shildi",
  "New password for this person (at least 12 characters)": "Bu xodim uchun yangi parol (kamida 12 belgi)",
  "Password updated. The person was signed out.": "Parol yangilandi. Xodim tizimdan chiqarildi.",
  "Delete this staff account?": "Bu xodim hisobi o'chirilsinmi?",
  "Deactivate this account? The person is signed out at once.": "Hisob o'chirilsinmi? Xodim darhol tizimdan chiqariladi.",
  "No staff accounts yet. Add a cashier and a cook so they can sign in on their own phones.": "Hali xodim hisoblari yo'q. Kassir va oshpaz qo'shing, ular o'z telefonlaridan kira oladi.",
  "Membership": "A'zolik", "Paid until": "To'langan muddat", "Monthly fee": "Oylik to'lov",
  "Paid orders this month": "Shu oydagi to'langan buyurtmalar",
  "Your membership ended. Customers can still order for a few more days. Please pay to keep ordering open.": "A'zolik muddati tugadi. Mijozlar yana bir necha kun buyurtma bera oladi. Buyurtmalar to'xtamasligi uchun to'lovni amalga oshiring.",
  "Your membership has expired. Customers cannot place new orders. Contact the platform administrator to renew it.": "A'zolik muddati tugadi. Mijozlar yangi buyurtma bera olmaydi. Yangilash uchun platforma administratoriga murojaat qiling.",
  "Your membership ends soon.": "A'zolik muddati yaqinda tugaydi.",
  "This restaurant is not taking orders right now. Please ask the staff.": "Restoran hozir buyurtma qabul qilmayapti. Iltimos, xodimlardan so'rang.",
  "Ordering is closed": "Buyurtma berish yopiq",
  "Open the kitchen screen": "Oshxona oynasi", "Open the cashier screen": "Kassa oynasi",
  "Restaurant owner access is required": "Restoran egasi huquqi talab qilinadi",
  "Phone number or password is incorrect": "Telefon raqami yoki parol noto'g'ri",
  "Your account does not have access to this page": "Hisobingizda bu sahifaga kirish huquqi yo'q",
  "Please sign in": "Iltimos, tizimga kiring", "Please sign in again": "Iltimos, qaytadan kiring",
  "Your current password is incorrect": "Joriy parolingiz noto'g'ri",
  "An account with this phone number already exists": "Bu telefon raqami bilan hisob allaqachon mavjud"
});

Object.assign(translations.ru, {
  "Sign in": "Войти", "Phone number": "Номер телефона", "Password": "Пароль",
  "Managers, cashiers, kitchen staff and platform administrators all sign in here.": "Менеджеры, кассиры, сотрудники кухни и администраторы платформы входят здесь.",
  "New restaurant?": "Новый ресторан?", "Register your restaurant": "Зарегистрируйте ресторан",
  "Manager": "Менеджер", "Platform administrator": "Администратор платформы",
  "Change password": "Сменить пароль", "Sign out": "Выйти", "Password changed": "Пароль изменён",
  "Current password": "Текущий пароль", "New password (at least 12 characters)": "Новый пароль (не менее 12 символов)",
  "Staff": "Сотрудники", "Add a staff account": "Добавить учётную запись сотрудника", "Name": "Имя",
  "Phone number (they sign in with it)": "Номер телефона (для входа)", "Role": "Роль",
  "Cashier: confirms payments": "Кассир: подтверждает оплату",
  "Kitchen: cooks orders and sets dish availability": "Кухня: готовит заказы и отмечает наличие блюд",
  "Password (at least 12 characters)": "Пароль (не менее 12 символов)", "Add staff account": "Добавить сотрудника",
  "Active": "Активен", "Deactivated": "Отключён", "(you)": "(вы)",
  "Deactivate": "Отключить", "Activate": "Включить", "Reset password": "Сбросить пароль",
  "Delete": "Удалить", "Staff account added": "Сотрудник добавлен",
  "New password for this person (at least 12 characters)": "Новый пароль для сотрудника (не менее 12 символов)",
  "Password updated. The person was signed out.": "Пароль обновлён. Сотрудник вышел из системы.",
  "Delete this staff account?": "Удалить эту учётную запись?",
  "Deactivate this account? The person is signed out at once.": "Отключить учётную запись? Сотрудник сразу выйдет из системы.",
  "No staff accounts yet. Add a cashier and a cook so they can sign in on their own phones.": "Пока нет сотрудников. Добавьте кассира и повара, чтобы они входили со своих телефонов.",
  "Membership": "Членство", "Paid until": "Оплачено до", "Monthly fee": "Ежемесячный платёж",
  "Paid orders this month": "Оплаченных заказов за месяц",
  "Your membership ended. Customers can still order for a few more days. Please pay to keep ordering open.": "Членство закончилось. Гости ещё несколько дней могут заказывать. Оплатите, чтобы заказы не закрылись.",
  "Your membership has expired. Customers cannot place new orders. Contact the platform administrator to renew it.": "Членство истекло. Гости не могут делать новые заказы. Свяжитесь с администратором платформы для продления.",
  "Your membership ends soon.": "Членство скоро закончится.",
  "This restaurant is not taking orders right now. Please ask the staff.": "Ресторан сейчас не принимает заказы. Обратитесь к персоналу.",
  "Ordering is closed": "Приём заказов закрыт",
  "Phone number or password is incorrect": "Неверный номер телефона или пароль",
  "Your account does not have access to this page": "У вашей учётной записи нет доступа к этой странице",
  "Please sign in": "Пожалуйста, войдите", "Please sign in again": "Пожалуйста, войдите снова",
  "Your current password is incorrect": "Текущий пароль неверный",
  "An account with this phone number already exists": "Учётная запись с этим номером уже существует"
});

Object.assign(translations.uz, {
 "New dish": "Yangi taom",
 "Edit dish": "Taomni tahrirlash",
 "Menu category": "Menyu toifasi",
 "Choose or type a category": "Toifani tanlang yoki yozing",
 "Customers get a filter tab for each category used by a dish. Choose a suggestion or type a new category.": "Mijozlar taom ishlatilgan har bir toifa uchun filtr yorlig'ini oladi. Tavsiyani tanlang yoki yangi toifa yozing.",
 "Price (UZS)": "Narx (UZS)",
 "Description": "Tavsif",
 "Stock limit (leave empty for unlimited)": "Zaxira chegarasi (cheksiz uchun bo'sh qoldiring)",
 "Photo (optional)": "Rasm (ixtiyoriy)",
 "Choose photo from device": "Qurilmadan rasm tanlash",
 "Change photo": "Rasmni almashtirish",
 "Remove photo": "Rasmni olib tashlash",
 "Options, one group per line": "Variantlar, har bir guruh alohida qatorda"
});
Object.assign(translations.ru, {
 "New dish": "Новое блюдо",
 "Edit dish": "Редактировать блюдо",
 "Menu category": "Категория меню",
 "Choose or type a category": "Выберите или введите категорию",
 "Customers get a filter tab for each category used by a dish. Choose a suggestion or type a new category.": "Гости получают вкладку-фильтр для каждой категории, в которой есть блюдо. Выберите подсказку или введите новую категорию.",
 "Price (UZS)": "Цена (UZS)",
 "Description": "Описание",
 "Stock limit (leave empty for unlimited)": "Лимит остатка (оставьте пустым — без лимита)",
 "Photo (optional)": "Фото (необязательно)",
 "Choose photo from device": "Выбрать фото на устройстве",
 "Change photo": "Заменить фото",
 "Remove photo": "Удалить фото",
 "Options, one group per line": "Варианты, одна группа на строку"
});

let currentLang = store.get("language", "uz");
function t(text) {
  if (currentLang === "uz" || currentLang === "ru") return translations[currentLang][text] || text;
  return text;
}

function translateSentence(text) {
  if (!text) return text;
  const original = String(text).trim();
  if (t(original) !== original) return t(original);
  let translated = text;
  if (currentLang === "uz" || currentLang === "ru") {
    const keys = Object.keys(translations[currentLang]).sort((a, b) => b.length - a.length);
    for (const key of keys) {
      if (key.length >= 3 && translated.includes(key)) {
        translated = translated.split(key).join(translations[currentLang][key]);
      }
    }
  }
  if (currentLang === "uz") {
    if (/^Waiting for payment \(\d+\)$/.test(original)) return original.replace("Waiting for payment", "To'lov kutilmoqda");
    if (/^New \(\d+\)$/.test(original)) return original.replace("New", "Yangi");
    if (/^Cooking \(\d+\)$/.test(original)) return original.replace("Cooking", "Pishirilmoqda");
    if (/^Ready \(\d+\)$/.test(original)) return original.replace("Ready", "Tayyor");
    if (/^Confirmed today$/.test(original)) return "Bugun tasdiqlangan";
    if (/^\d+ min ago$/.test(original)) return original.replace("min ago", "daqiqa oldin");
    if (/^\d+ left$/.test(original)) return original.replace("left", "qoldi");
    if (/^\d+ item\(s\)$/.test(original)) return original.replace("item(s)", "ta element");
    if (/^Amount to pay:/.test(original)) return original.replace("Amount to pay:", "To'lov summasi:");
    if (/^Paying on this phone\?/.test(original)) return original.replace("Paying on this phone?", "Bu telefonda to'lmoqchimisiz?");
    if (/^Save the QR/.test(original)) return original.replace("Save the QR", "QR kodni saqlash");
    if (/^then choose/.test(original)) return original.replace("then choose", "keyin tanlang");
    if (/^Payment screenshot or PDF \(recommended\)$/.test(original)) return "To'lov skrinshoti yoki PDF (tavsiya etiladi)";
    if (/^Receipt or transaction number \(optional\)$/.test(original)) return "Chek yoki tranzaksiya raqami (ixtiyoriy)";
    if (/^Choose File$/.test(original)) return "Faylni tanlash";
    if (/^No file chosen$/.test(original)) return "Fayl tanlanmagan";
  }
  if (currentLang === "ru") {
    if (/^Waiting for payment \(\d+\)$/.test(original)) return original.replace("Waiting for payment", "Ожидание оплаты");
    if (/^New \(\d+\)$/.test(original)) return original.replace("New", "Новые");
    if (/^Cooking \(\d+\)$/.test(original)) return original.replace("Cooking", "Готовятся");
    if (/^Ready \(\d+\)$/.test(original)) return original.replace("Ready", "Готово");
    if (/^\d+ min ago$/.test(original)) return original.replace("min ago", "мин назад");
    if (/^\d+ left$/.test(original)) return original.replace("left", "осталось");
    if (/^\d+ item\(s\)$/.test(original)) return original.replace("item(s)", "поз.");
    if (/^Amount to pay:/.test(original)) return original.replace("Amount to pay:", "Сумма к оплате:");
    if (/^Paying on this phone\?/.test(original)) return original.replace("Paying on this phone?", "Оплачиваете с этого телефона?");
    if (/^Save the QR/.test(original)) return original.replace("Save the QR", "Сохранить QR");
    if (/^then choose/.test(original)) return original.replace("then choose", "затем выберите");
    if (/^Payment screenshot or PDF \(recommended\)$/.test(original)) return "Скриншот оплаты или PDF (рекомендуется)";
    if (/^Receipt or transaction number \(optional\)$/.test(original)) return "Номер чека или транзакции (необязательно)";
    if (/^Choose File$/.test(original)) return "Выбрать файл";
    if (/^No file chosen$/.test(original)) return "Файл не выбран";
  }
  return translated;
}

function translateWholeDocument(root = document) {
  if (currentLang === "en") return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  nodes.forEach(node => {
    if (!node.parentElement || ["SCRIPT", "STYLE", "TEXTAREA"].includes(node.parentElement.tagName)) return;
    const before = node.nodeValue;
    const translated = translateSentence(before);
    if (translated !== before) node.nodeValue = translated;
  });
  root.querySelectorAll("option,button,label,summary").forEach(el => {
    if (!el.childNodes.length) return;
    el.childNodes.forEach(node => {
      if (node.nodeType === Node.TEXT_NODE) {
        const translated = translateSentence(node.nodeValue);
        if (translated !== node.nodeValue) node.nodeValue = translated;
      }
    });
  });
  root.querySelectorAll("option").forEach(el => {
    el.textContent = translateSentence(el.textContent);
  });
  root.querySelectorAll("input[placeholder],textarea[placeholder]").forEach(el => {
    el.placeholder = translateSentence(el.placeholder);
  });
}

function applyLanguage() {
  document.documentElement.lang = currentLang === "uz" ? "uz" : currentLang === "ru" ? "ru" : "en";
  document.querySelectorAll("input[placeholder],textarea[placeholder]").forEach(el => {
    if (el.dataset.i18nPlaceholder) el.placeholder = t(el.dataset.i18nPlaceholder);
  });
  document.querySelectorAll("[data-i18n]").forEach(el => {
    el.textContent = t(el.dataset.i18n);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach(el => {
    el.placeholder = t(el.dataset.i18nPlaceholder);
  });
  translateWholeDocument();
}
function addLanguageSwitcher() {
  const header = document.querySelector("header");
  if (!header) return;
  let wrap = document.querySelector(".language-switch");
  if (!wrap) {
    wrap = document.createElement("label");
    wrap.className = "language-switch";
    wrap.innerHTML = '<select aria-label="Language"><option value="en">English</option><option value="uz">O‘zbekcha</option><option value="ru">Русский</option></select>';
    header.append(wrap);
  }
  const select = wrap.querySelector("select");
  select.value = currentLang;
  select.onchange = () => {
    currentLang = select.value;
    store.set("language", currentLang);
    location.reload();
  };
}
document.addEventListener("DOMContentLoaded", () => { applyLanguage(); addLanguageSwitcher(); });
const itemText = i => `${i.qty} × ${esc(i.name)}` +
  (i.labels.length ? `<div class="muted">${i.labels.map(esc).join(", ")}</div>` : "") +
  (i.note ? `<div class="muted">${translateSentence("Note:")} ${esc(i.note)}</div>` : "");
// ---------- signed-in staff screens (admin, cashier, kitchen) ----------
// One login page (/login) serves every role. A screen lists the roles it accepts; anyone else is sent
// to their own home page, and a signed-out visitor is sent to /login and brought back afterwards.
const ROLE_LABEL = {platform_admin: "Platform administrator", owner: "Manager", cashier: "Cashier", kitchen: "Kitchen"};
const dateText = ts => new Date(ts * 1000).toLocaleDateString();

function changePasswordDialog() {
  let d = $("#pwdlg");
  if (!d) {
    d = document.createElement("dialog"); d.id = "pwdlg";
    d.innerHTML = `<form><h2>Change password</h2>
      <label>Current password <input name="current" type="password" autocomplete="current-password" required></label>
      <label>New password (at least 12 characters) <input name="next" type="password" minlength="12" maxlength="128" autocomplete="new-password" required></label>
      <div class="row"><button>Save</button><button type="button" class="alt" data-close>Cancel</button></div></form>`;
    document.body.append(d);
    d.querySelector("[data-close]").onclick = () => d.close();
    d.querySelector("form").onsubmit = async e => {
      e.preventDefault();
      const f = e.currentTarget;
      try {
        await api("/api/auth/password", "POST", {current_password: f.current.value, new_password: f.next.value});
        f.reset(); d.close(); toast("Password changed");
      } catch (err) { toast(err.message); }
    };
    translateWholeDocument(d);
  }
  d.showModal();
}

function staffLogin(url, onData, allowed = ["owner"]) {
  const header = document.querySelector("header");
  const box = document.createElement("div");
  box.className = "who"; box.hidden = true;
  box.innerHTML = `<span class="who-name"></span><button type="button" class="alt" data-pw>Change password</button><button type="button" class="alt" data-out>Sign out</button>`;
  header.append(box);
  const nav = document.createElement("nav");
  nav.className = "staffnav"; nav.hidden = true;
  header.querySelector("h1").after(nav);
  let lastAccessError = "";
  let ready = false;

  function showWho(me) {
    const place = me.restaurant_name ? me.restaurant_name + " · " : "";
    const role = translateSentence(ROLE_LABEL[me.role] || me.role);
    box.querySelector(".who-name").textContent = me.name === ROLE_LABEL[me.role] ? role : `${me.name} · ${role}`;
    box.hidden = false;
    if (me.role === "owner") {   // the manager can open every restaurant screen
      nav.innerHTML = [["/admin", "Admin"], ["/kitchen", "Kitchen"], ["/cashier", "Cashier"]].map(([href, label]) =>
        `<a href="${href}" class="${location.pathname === href ? "on" : ""}">${translateSentence(label)}</a>`).join("");
      nav.hidden = false;
    }
  }

  async function load() {
    try {
      const me = await api("/api/auth/me");
      if (!allowed.includes(me.role)) { location.replace(me.home); return; }
      const d = await api(typeof url === "function" ? url() : url);
      if (!ready) { showWho(me); ready = true; }
      $("#app").hidden = false;
      lastAccessError = "";
      onData(d, me);
      if (typeof translateWholeDocument === "function") translateWholeDocument();
    } catch (e) {
      if (e.status === 401) { location.replace("/login?next=" + encodeURIComponent(location.pathname)); return; }
      if (lastAccessError !== e.message) toast(e.message);
      lastAccessError = e.message;
      if (e.status === 403) $("#app").hidden = true;   // restaurant suspended, or no access to this screen
    }
  }

  box.onclick = async e => {
    const b = e.target.closest("button"); if (!b) return;
    if ("pw" in b.dataset) changePasswordDialog();
    if ("out" in b.dataset) {
      try { await api("/api/auth/logout", "POST"); } catch (error) { toast(error.message); }
      location.replace("/login");
    }
  };
  load();
  return {
    load,
    async send(u, method, body) {
      try { await api(u, method, body); await load(); return true; }
      catch (e) { toast(e.message); await load(); return false; }
    }
  };
}

// ---------- notification bar, sound, vibration, phone notification ----------
let audioCtx = null;
function unlockSound() {  // browsers only allow sound after the user has tapped something
  try { audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)(); audioCtx.resume(); } catch {}
}
document.addEventListener("pointerdown", unlockSound, {once: true});
function beep(times = 2) {
  if (!audioCtx) return;
  for (let i = 0; i < times; i++) {
    const o = audioCtx.createOscillator(), g = audioCtx.createGain(), t = audioCtx.currentTime + i * 0.35;
    o.frequency.value = 880; o.connect(g); g.connect(audioCtx.destination);
    g.gain.setValueAtTime(0.25, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.3);
    o.start(t); o.stop(t + 0.3);
  }
}
// Phone notifications need HTTPS (or localhost). On plain http the bar, sound and vibration still work.
async function askNotificationPermission() {
  if ("Notification" in window && Notification.permission === "default") {
    try { await Notification.requestPermission(); } catch {}
  }
}
function systemNotify(title, body) {
  if (!("Notification" in window) || Notification.permission !== "granted" || !document.hidden) return;
  try { new Notification(title, {body}); } catch {}
}
// Fixed bar at the top of the screen. Messages stay until tapped.
function showNotices(list, {title = "Update", sound = 2} = {}) {
  if (!list.length) return;
  let bar = $("#notice");
  if (!bar) {
    bar = document.createElement("div"); bar.id = "notice"; document.body.prepend(bar);
    bar.onclick = e => { const m = e.target.closest(".msg"); if (m) m.remove(); if (!bar.children.length) bar.hidden = true; };
  }
  for (const n of list) {
    const d = document.createElement("div");
    d.className = "msg " + (n.event || ""); d.innerHTML = `${esc(n.message)}<span>✕</span>`;
    bar.prepend(d);
    systemNotify(title, n.message);
  }
  while (bar.children.length > 4) bar.lastChild.remove();
  bar.hidden = false;
  beep(sound);
  if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
}
