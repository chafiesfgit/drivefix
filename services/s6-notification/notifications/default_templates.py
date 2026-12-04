"""Built-in message texts, used when the database has no template for a (type, language).

Layout: DEFAULTS[type][language] = (title, body). {{name}} is replaced by a variable.
Rows in the `templates` table (loaded from contract/seed/s6-notification.json) win over these.
"""

DEFAULTS = {
    "OTP_CODE": {
        "en": ("Your DriveFix code", "Your DriveFix code is {{code}}. Valid for 5 minutes."),
        "fr": ("Votre code DriveFix", "Votre code DriveFix est {{code}}. Valable 5 minutes."),
        "ar": ("رمز DriveFix", "رمز التحقق الخاص بك هو {{code}}. صالح لمدة 5 دقائق."),
    },
    "PASSWORD_RESET": {
        "en": ("Password reset code", "Your DriveFix password reset code is {{code}}. Valid for 5 minutes."),
        "fr": ("Code de réinitialisation", "Votre code de réinitialisation DriveFix est {{code}}. Valable 5 minutes."),
        "ar": ("رمز إعادة تعيين كلمة المرور", "رمز إعادة تعيين كلمة المرور هو {{code}}. صالح لمدة 5 دقائق."),
    },
    "ACCOUNT_PENDING": {
        "en": ("Account under review", "Your account is waiting for approval by an administrator."),
        "fr": ("Compte en attente", "Votre compte attend la validation d'un administrateur."),
        "ar": ("الحساب قيد المراجعة", "حسابك في انتظار موافقة المسؤول."),
    },
    "ACCOUNT_APPROVED": {
        "en": ("Account approved", "Your DriveFix account was approved. You can now use all features."),
        "fr": ("Compte approuvé", "Votre compte DriveFix a été approuvé. Vous pouvez tout utiliser."),
        "ar": ("تمت الموافقة على الحساب", "تمت الموافقة على حسابك في DriveFix. يمكنك الآن استعمال كل الميزات."),
    },
    "ACCOUNT_REJECTED": {
        "en": ("Account rejected", "Your account was rejected. Reason: {{reason}}"),
        "fr": ("Compte refusé", "Votre compte a été refusé. Motif : {{reason}}"),
        "ar": ("تم رفض الحساب", "تم رفض حسابك. السبب: {{reason}}"),
    },
    "ORDER_PLACED": {
        "en": ("New order", "Order {{orderId}} was placed."),
        "fr": ("Nouvelle commande", "La commande {{orderId}} a été passée."),
        "ar": ("طلب جديد", "تم تقديم الطلب {{orderId}}."),
    },
    "ORDER_CONFIRMED": {
        "en": ("Order confirmed", "Order {{orderId}} was confirmed by the supplier."),
        "fr": ("Commande confirmée", "La commande {{orderId}} a été confirmée par le fournisseur."),
        "ar": ("تم تأكيد الطلب", "تم تأكيد الطلب {{orderId}} من طرف المورد."),
    },
    "ORDER_SHIPPED": {
        "en": ("Order shipped", "Order {{orderId}} is on its way."),
        "fr": ("Commande expédiée", "La commande {{orderId}} est en route."),
        "ar": ("تم شحن الطلب", "الطلب {{orderId}} في الطريق إليك."),
    },
    "ORDER_DELIVERED": {
        "en": ("Order delivered", "Order {{orderId}} was delivered."),
        "fr": ("Commande livrée", "La commande {{orderId}} a été livrée."),
        "ar": ("تم تسليم الطلب", "تم تسليم الطلب {{orderId}}."),
    },
    "ORDER_CANCELLED": {
        "en": ("Order cancelled", "Order {{orderId}} was cancelled."),
        "fr": ("Commande annulée", "La commande {{orderId}} a été annulée."),
        "ar": ("تم إلغاء الطلب", "تم إلغاء الطلب {{orderId}}."),
    },
    "BOOKING_REQUESTED": {
        "en": ("New booking request", "A driver asked for a booking on {{date}}."),
        "fr": ("Nouvelle demande de réservation", "Un conducteur demande une réservation le {{date}}."),
        "ar": ("طلب حجز جديد", "سائق يطلب حجزا بتاريخ {{date}}."),
    },
    "BOOKING_CONFIRMED": {
        "en": ("Booking confirmed", "Your booking on {{date}} was confirmed."),
        "fr": ("Réservation confirmée", "Votre réservation du {{date}} est confirmée."),
        "ar": ("تم تأكيد الحجز", "تم تأكيد حجزك بتاريخ {{date}}."),
    },
    "BOOKING_REJECTED": {
        "en": ("Booking rejected", "Your booking on {{date}} was rejected by the mechanic."),
        "fr": ("Réservation refusée", "Votre réservation du {{date}} a été refusée par le mécanicien."),
        "ar": ("تم رفض الحجز", "تم رفض حجزك بتاريخ {{date}} من طرف الميكانيكي."),
    },
    "BOOKING_CANCELLED": {
        "en": ("Booking cancelled", "The booking on {{date}} was cancelled."),
        "fr": ("Réservation annulée", "La réservation du {{date}} a été annulée."),
        "ar": ("تم إلغاء الحجز", "تم إلغاء الحجز بتاريخ {{date}}."),
    },
    "BOOKING_DONE": {
        "en": ("Service finished", "Your service on {{date}} is done. You can leave a review."),
        "fr": ("Service terminé", "Votre service du {{date}} est terminé. Vous pouvez laisser un avis."),
        "ar": ("انتهت الخدمة", "انتهت خدمتك بتاريخ {{date}}. يمكنك ترك تقييم."),
    },
    "TOW_ASSIGNED": {
        "en": ("Tow driver assigned", "A tow driver is on the way. ETA {{eta}} min."),
        "fr": ("Dépanneur assigné", "Un dépanneur est en route. Arrivée dans {{eta}} min."),
        "ar": ("تم تعيين سائق السحب", "سائق السحب في الطريق. الوصول خلال {{eta}} دقيقة."),
    },
    "TOW_ARRIVED": {
        "en": ("Tow driver arrived", "Your tow driver has arrived."),
        "fr": ("Dépanneur arrivé", "Votre dépanneur est arrivé."),
        "ar": ("وصل سائق السحب", "وصل سائق السحب إلى موقعك."),
    },
    "TOW_COMPLETED": {
        "en": ("Tow completed", "Your tow request is completed."),
        "fr": ("Remorquage terminé", "Votre demande de remorquage est terminée."),
        "ar": ("اكتمل السحب", "تم إكمال طلب السحب الخاص بك."),
    },
    "TOW_NO_DRIVER": {
        "en": ("No tow driver available", "No tow driver accepted yet. Call the hotline."),
        "fr": ("Aucun dépanneur disponible", "Aucun dépanneur n'a accepté. Appelez la hotline."),
        "ar": ("لا يوجد سائق متاح", "لم يقبل أي سائق بعد. اتصل بالخط الساخن."),
    },
    "PAYMENT_PAID": {
        "en": ("Payment received", "Your payment of {{amount}} DZD was received."),
        "fr": ("Paiement reçu", "Votre paiement de {{amount}} DA a été reçu."),
        "ar": ("تم استلام الدفع", "تم استلام دفعتك بقيمة {{amount}} دج."),
    },
    "PAYMENT_FAILED": {
        "en": ("Payment failed", "Your payment of {{amount}} DZD failed. Please try again."),
        "fr": ("Paiement échoué", "Votre paiement de {{amount}} DA a échoué. Veuillez réessayer."),
        "ar": ("فشل الدفع", "فشلت دفعتك بقيمة {{amount}} دج. يرجى المحاولة مرة أخرى."),
    },
}
