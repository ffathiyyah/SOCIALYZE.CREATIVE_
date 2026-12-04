import json
import re
import html
import hashlib
import hmac
import urllib.request
from urllib.parse import urlparse, urljoin

import midtransclient

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.http import JsonResponse, HttpResponseBadRequest, FileResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.csrf import ensure_csrf_cookie, csrf_exempt
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from django.utils.http import url_has_allowed_host_and_scheme

from .models import (
    Order,
    OrderDeliverable,
    Consultation,
    ConsultationMessage,
    UserProfile,
    Article,
    ArticleCategory,
    Service,
    Package,
    Portfolio,
    AboutContent,
    FAQ,
)
from .forms import (
    RegisterForm,
    ProfileForm,
    UserProfileForm,
    ServiceForm,
    ArticleForm,
    PackageForm,
    PortfolioForm,
    AboutContentForm,
    FAQForm,
)


# =========================================================
# HELPER JSON
# =========================================================

def json_body(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError):
        return None


# =========================================================
# API PESANAN / CHECKOUT MIDTRANS
# =========================================================

@require_POST
def orders_api(request):

    if not request.user.is_authenticated:
        return JsonResponse({
            "error": "Silakan login atau daftar terlebih dahulu sebelum melakukan pemesanan.",
            "login_url": "/login/?next=%2F%3Fcheckout%3D1",
        }, status=401)

    data = json_body(request)

    if data is None:
        return HttpResponseBadRequest("JSON tidak valid.")

    # Gunakan email akun yang sedang login.
    data["email"] = (request.user.email or "").strip()

    if not data["email"]:
        return JsonResponse({
            "error": "Akun kamu belum memiliki email. Lengkapi email akun terlebih dahulu."
        }, status=400)
    required = ["name", "email", "phone", "payment", "items"]
    if any(not data.get(key) for key in required):
        return JsonResponse({
            "error": "Lengkapi nama, email, nomor WhatsApp, metode pembayaran, dan paket."
        }, status=400)

    try:
        validate_email(str(data["email"]).strip())
    except ValidationError:
        return JsonResponse({"error": "Format email tidak valid."}, status=400)

    payment_options = {
        "QRIS (demo)": {
            "method": "QRIS",
            "enabled": ["other_qris"],
        },
        "Virtual Account (demo)": {
            "method": "VIRTUAL_ACCOUNT",
            "enabled": ["bank_transfer"],
        },
    }

    payment = data["payment"]
    if payment not in payment_options:
        return JsonResponse({
            "error": "Silakan pilih QRIS atau Virtual Account."
        }, status=400)

    items = data["items"]
    if not isinstance(items, list) or not items:
        return JsonResponse({
            "error": "Keranjang pesanan kosong atau tidak valid."
        }, status=400)

    # Harga divalidasi dari server agar tidak bisa dimanipulasi dari browser.
    allowed = {
        "Paket Starter Branding": 700000,
        "Paket Silver Sosial Media": 1600000,
        "Paket Gold Digital Strategy": 2500000,
    }

    cleaned_items = []
    for item in items:
        if not isinstance(item, dict):
            return JsonResponse({"error": "Data paket tidak valid."}, status=400)

        name = item.get("name")
        if name not in allowed:
            return JsonResponse({
                "error": "Paket tidak dikenal. Muat ulang halaman."
            }, status=400)

        cleaned_items.append({
            "name": name,
            "price": allowed[name],
        })

    total = sum(item["price"] for item in cleaned_items)

    server_key = getattr(settings, "MIDTRANS_SERVER_KEY", "")
    if not server_key:
        return JsonResponse({
            "error": "Midtrans Server Key belum dikonfigurasi."
        }, status=500)

    order = Order.objects.create(
        name=str(data["name"]).strip()[:120],
        email=str(data["email"]).strip(),
        phone=str(data["phone"]).strip()[:40],
        notes=str(data.get("notes", "")).strip(),
        payment_method=payment_options[payment]["method"],
        payment_status="PENDING",
        items=cleaned_items,
        total=total,
    )

    try:
        snap = midtransclient.Snap(
            is_production=settings.MIDTRANS_IS_PRODUCTION,
            server_key=server_key,
        )

        param = {
            "transaction_details": {
                "order_id": order.reference,
                "gross_amount": int(total),
            },
           "callbacks": {
    "finish": (
        "https://socialyze-creative-agency.vercel.app/"
        f"?payment=return&order={order.reference}"
    ),
},
            "item_details": [
                {
                    "id": str(index + 1),
                    "price": int(item["price"]),
                    "quantity": 1,
                    "name": item["name"][:50],
                }
                for index, item in enumerate(cleaned_items)
            ],
            "customer_details": {
                "first_name": order.name[:50],
                "email": order.email,
                "phone": order.phone,
            },
            "enabled_payments": payment_options[payment]["enabled"],
        }

        transaction_result = snap.create_transaction(param)
        redirect_url = transaction_result.get("redirect_url")

        if not redirect_url:
            raise ValueError("URL pembayaran tidak diterima dari Midtrans.")

    except Exception as e:
        print("ERROR PAYMENT MIDTRANS:", repr(e))
        return JsonResponse({
            "error": (
                f"Pesanan {order.reference} sudah tersimpan, "
                "tetapi halaman pembayaran gagal dibuat. "
                "Periksa terminal Django untuk detail error."
            )
        }, status=502)

    return JsonResponse({
        "id": order.reference,
        "name": order.name,
        "status": order.status,
        "payment_status": order.payment_status,
        "redirect_url": redirect_url,
    }, status=201)


# =========================================================
# API DATA PESANAN ADMIN
# =========================================================

@staff_member_required(login_url="staff_login")
@require_GET
def orders_list_api(request):
    return JsonResponse({
        "orders": [
            order_to_dict(order)
            for order in Order.objects.all().order_by("-created_at")
        ]
    })


def order_to_dict(order):
    return {
        "id": order.id,
        "reference": order.reference,
        "date": order.created_at.isoformat(),
        "name": order.name,
        "email": order.email,
        "phone": order.phone,
        "notes": order.notes,
        "payment": order.payment_method,
        "items": order.items,
        "total": order.total,
        "status": order.status,
    }


@staff_member_required(login_url="staff_login")
@require_http_methods(["PATCH", "DELETE"])
def order_detail_api(request, order_id):
    order = get_object_or_404(Order, pk=order_id)

    if request.method == "DELETE":
        order.delete()
        return JsonResponse({"ok": True})

    data = json_body(request)
    if not data or data.get("status") not in dict(Order.STATUS_CHOICES):
        return JsonResponse({"error": "Status tidak valid."}, status=400)

    order.status = data["status"]
    order.save(update_fields=["status"])
    return JsonResponse({"ok": True, "status": order.status})


# =========================================================
# KONSULTASI
# =========================================================

@require_POST
def submit_consultation(request):
    data = json_body(request)

    if data is None:
        return HttpResponseBadRequest("JSON tidak valid.")

    required = ["name", "email", "service", "budget", "brief"]
    if any(not str(data.get(key, "")).strip() for key in required):
        return JsonResponse({
            "error": "Semua data konsultasi wajib diisi."
        }, status=400)

    try:
        validate_email(str(data["email"]).strip())
    except ValidationError:
        return JsonResponse({"error": "Format email tidak valid."}, status=400)

    if len(str(data["brief"]).strip()) < 10:
        return JsonResponse({"error": "Brief minimal 10 karakter."}, status=400)

    consultation = Consultation.objects.create(
        name=str(data["name"]).strip()[:120],
        email=str(data["email"]).strip(),
        service=str(data["service"]).strip()[:120],
        budget=str(data["budget"]).strip()[:100],
        brief=str(data["brief"]).strip(),
    )

    return JsonResponse({
        "id": consultation.reference,
        "name": consultation.name,
        "status": consultation.status,
    }, status=201)


@staff_member_required(login_url="staff_login")
@require_GET
def consultations_api(request):
    return JsonResponse({
        "consultations": [
            {
                "id": consultation.id,
                "reference": consultation.reference,
                "date": consultation.created_at.isoformat(),
                "name": consultation.name,
                "email": consultation.email,
                "service": consultation.service,
                "budget": consultation.budget,
                "brief": consultation.brief,
                "status": consultation.status,
            }
            for consultation in Consultation.objects.all().order_by("-created_at")
        ]
    })


# =========================================================
# AKSI PESANAN ADMIN
# =========================================================

@staff_member_required(login_url="staff_login")
@require_POST
def update_order_status(request, order_id):
    order = get_object_or_404(Order, pk=order_id)
    new_status = request.POST.get("status")

    if new_status in dict(Order.STATUS_CHOICES):
        order.status = new_status
        order.save(update_fields=["status"])
        messages.success(request, f"Status pesanan {order.reference} diperbarui.")
    else:
        messages.error(request, "Status pesanan tidak valid.")

    if request.POST.get("next") == "admin_orders":
        return redirect("admin_orders")
    return redirect("dashboard")


@staff_member_required(login_url="staff_login")
@require_POST
def delete_order(request, order_id):
    order = get_object_or_404(Order, pk=order_id)
    reference = order.reference
    order.delete()
    messages.success(request, f"Pesanan {reference} dihapus.")
    return redirect("dashboard")


# =========================================================
# REGISTER, LOGIN, DAN PROFIL
# =========================================================


def register(request):
    next_url = request.POST.get("next") or request.GET.get("next", "")

    if request.user.is_authenticated:
        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(next_url)
        return redirect("user_dashboard")

    form = RegisterForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        user = form.save()
        UserProfile.objects.get_or_create(user=user)
        login(request, user)

        messages.success(
            request,
            "Akun berhasil dibuat. Selamat datang di Socialyze!"
        )

        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(next_url)

        return redirect("user_dashboard")

    return render(request, "website/register.html", {
        "form": form,
        "next_url": next_url,
    })


def user_login(request):
    next_url = request.POST.get("next") or request.GET.get("next", "")

    if request.user.is_authenticated:
        if request.user.is_staff:
            return redirect("dashboard")

        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(next_url)

        return redirect("user_dashboard")

    error = ""

    if request.method == "POST":
        user = authenticate(
            request,
            username=request.POST.get("username", "").strip(),
            password=request.POST.get("password", ""),
        )

        if user is not None:
            login(request, user)

            if user.is_staff:
                return redirect("dashboard")

            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)

            return redirect("user_dashboard")

        error = "Username atau password salah."

    return render(request, "website/login.html", {
        "error": error,
        "next_url": next_url,
    })


@login_required
@require_http_methods(["GET", "POST"])
def user_dashboard(request):
    if request.user.is_staff:
        return redirect("dashboard")

    profile, _created = UserProfile.objects.get_or_create(
        user=request.user
    )

    if request.method == "POST":
        user_form = ProfileForm(
            request.POST,
            instance=request.user
        )
        profile_form = UserProfileForm(
            request.POST,
            instance=profile
        )

        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(
                request,
                "Profil berhasil diperbarui."
            )
            return redirect("user_dashboard")
    else:
        user_form = ProfileForm(instance=request.user)
        profile_form = UserProfileForm(instance=profile)

    orders = (
        Order.objects.filter(
            email__iexact=request.user.email
        ).prefetch_related(
            "deliverables"
        ).order_by("-created_at")
        if request.user.email
        else Order.objects.none()
    )

    total_orders = orders.count()
    completed_orders = orders.filter(status="Selesai").count()
    cancelled_orders = orders.filter(status="Dibatalkan").count()
    active_orders = total_orders - completed_orders - cancelled_orders

    return render(
        request,
        "website/user_dashboard.html",
        {
            "user_form": user_form,
            "profile_form": profile_form,
            "orders": orders,
            "total_orders": total_orders,
            "completed_orders": completed_orders,
            "active_orders": active_orders,
        }
    )


@login_required
@require_http_methods(["GET", "POST"])
def admin_profile(request):
    if not request.user.is_staff:
        return redirect("user_dashboard")

    profile, _created = UserProfile.objects.get_or_create(user=request.user)

    if request.method == "POST":
        user_form = ProfileForm(request.POST, instance=request.user)
        profile_form = UserProfileForm(request.POST, instance=profile)

        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(request, "Profil admin berhasil diperbarui.")
            return redirect("admin_profile")
    else:
        user_form = ProfileForm(instance=request.user)
        profile_form = UserProfileForm(instance=profile)

    return render(request, "website/profile.html", {
        "user_form": user_form,
        "profile_form": profile_form,
        "heading": "Perbarui Profil Admin",
        "back_url": "dashboard",
    })


# =========================================================
# AMBIL METADATA ARTIKEL DARI URL
# =========================================================

def get_article_metadata(url):
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL artikel tidak valid.")

    request_obj = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"},
    )

    with urllib.request.urlopen(request_obj, timeout=10) as response:
        content_type = response.headers.get("Content-Type", "")
        if "text/html" not in content_type:
            raise ValueError("Link bukan halaman artikel HTML.")

        page = response.read(1000000).decode("utf-8", errors="ignore")
        page_url = response.geturl()

    def get_meta(name):
        patterns = [
            rf'<meta[^>]+(?:property|name)=["\']{re.escape(name)}["\'][^>]+content=["\']([^"\']*)',
            rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]+(?:property|name)=["\']{re.escape(name)}["\']',
        ]
        for pattern in patterns:
            match = re.search(pattern, page, re.IGNORECASE)
            if match:
                return html.unescape(match.group(1).strip())
        return ""

    title = get_meta("og:title") or get_meta("twitter:title")
    excerpt = get_meta("og:description") or get_meta("description")
    image = get_meta("og:image") or get_meta("twitter:image")

    if not title:
        match = re.search(r"<title[^>]*>(.*?)</title>", page, re.IGNORECASE | re.DOTALL)
        title = html.unescape(match.group(1).strip()) if match else ""

    if not title:
        raise ValueError("Judul artikel tidak ditemukan.")

    return {
        "title": title[:180],
        "excerpt": excerpt[:300] or title[:300],
        "image": urljoin(page_url, image) if image else "",
    }


# =========================================================
# KELOLA ARTIKEL
# =========================================================

@staff_member_required(login_url="staff_login")
def admin_articles(request):
    if request.method == "POST":
        url = request.POST.get("source_url", "").strip()

        if not url:
            messages.error(request, "Masukkan link artikel terlebih dahulu.")
            return redirect("admin_articles")

        try:
            metadata = get_article_metadata(url)
            slug = slugify(metadata["title"]) or "artikel"

            if Article.objects.filter(slug=slug).exists():
                slug = f"{slug}-{timezone.now().strftime('%Y%m%d%H%M%S')}"

            now = timezone.now()
            Article.objects.create(
                title=metadata["title"],
                slug=slug,
                excerpt=metadata["excerpt"],
                body=metadata["excerpt"],
                image=metadata["image"] or None,
                source_url=url,
                status="published",
                created_at=now,
                updated_at=now,
            )
            messages.success(request, "Artikel berhasil ditambahkan!")
        except Exception as e:
            messages.error(request, f"Gagal mengambil artikel: {e}")

        return redirect("admin_articles")

    articles = Article.objects.all().order_by("-created_at")
    categories = ArticleCategory.objects.all()

    return render(request, "website/admin_articles.html", {
        "articles": articles,
        "total_articles": articles.count(),
        "categories": categories,
    })


@staff_member_required(login_url="staff_login")
@require_POST
def admin_article_delete(request, article_id):
    article = get_object_or_404(Article, id=article_id)
    article.delete()
    messages.success(request, "Artikel berhasil dihapus!")
    return redirect("admin_articles")


@staff_member_required(login_url="staff_login")
@require_http_methods(["GET", "POST"])
def admin_article_create(request):
    if request.method == "POST":
        form = ArticleForm(request.POST, request.FILES)
        if form.is_valid():
            article = form.save()
            messages.success(request, f'Artikel "{article.title}" berhasil dibuat.')
            return redirect("admin_articles")
    else:
        form = ArticleForm()

    return render(request, "website/admin_article_form.html", {
        "form": form,
        "page_title": "Tambah Artikel Baru",
        "button_text": "Simpan Artikel",
        "is_edit": False,
    })


@staff_member_required(login_url="staff_login")
@require_http_methods(["GET", "POST"])
def admin_article_edit(request, article_id):
    article = get_object_or_404(
        Article,
        id=article_id,
        source_url__in=["", None],
    )

    if request.method == "POST":
        form = ArticleForm(request.POST, request.FILES, instance=article)
        if form.is_valid():
            article = form.save()
            messages.success(request, f'Artikel "{article.title}" berhasil diperbarui.')
            return redirect("admin_articles")
    else:
        form = ArticleForm(instance=article)

    return render(request, "website/admin_article_form.html", {
        "form": form,
        "article": article,
        "page_title": "Edit Artikel",
        "button_text": "Simpan Perubahan",
        "is_edit": True,
    })


@staff_member_required(login_url="staff_login")
def admin_article_preview(request, article_id):
    article = get_object_or_404(Article, id=article_id)
    return render(request, "website/article_detail.html", {
        "article": article,
        "is_preview": True,
    })


@staff_member_required(login_url="staff_login")
@require_POST
def admin_article_publish(request, article_id):
    article = get_object_or_404(Article, id=article_id)
    article.status = "published"

    if not article.published_at:
        article.published_at = timezone.now()

    article.updated_at = timezone.now()
    article.save(update_fields=["status", "published_at", "updated_at"])
    messages.success(request, f'Artikel "{article.title}" berhasil diterbitkan.')
    return redirect("admin_articles")


@staff_member_required(login_url="staff_login")
@require_POST
def admin_article_unpublish(request, article_id):
    article = get_object_or_404(Article, id=article_id)
    article.status = "draft"
    article.updated_at = timezone.now()
    article.save(update_fields=["status", "updated_at"])
    messages.success(request, f'Artikel "{article.title}" berhasil dijadikan draft.')
    return redirect("admin_articles")


# =========================================================
# LAYANAN
# =========================================================

@staff_member_required(login_url="staff_login")
def admin_services(request):
    services = Service.objects.all().order_by("display_order", "id")
    return render(request, "website/admin_services.html", {
        "services": services,
        "total_services": services.count(),
    })


@staff_member_required(login_url="staff_login")
@require_http_methods(["GET", "POST"])
def admin_service_create(request):
    if request.method == "POST":
        form = ServiceForm(request.POST)
        if form.is_valid():
            service = form.save()
            messages.success(request, f'Layanan "{service.name}" berhasil ditambahkan.')
            return redirect("admin_services")
        messages.error(request, "Periksa kembali data layanan yang dimasukkan.")
    else:
        form = ServiceForm()

    return render(request, "website/admin_service_form.html", {
        "form": form,
        "page_title": "Tambah Layanan Baru",
        "button_text": "Simpan Layanan",
    })


@staff_member_required(login_url="staff_login")
@require_http_methods(["GET", "POST"])
def admin_service_edit(request, service_id):
    service = get_object_or_404(Service, id=service_id)

    if request.method == "POST":
        form = ServiceForm(request.POST, instance=service)
        if form.is_valid():
            service = form.save()
            messages.success(request, f'Layanan "{service.name}" berhasil diperbarui.')
            return redirect("admin_services")
        messages.error(request, "Periksa kembali data layanan yang dimasukkan.")
    else:
        form = ServiceForm(instance=service)

    return render(request, "website/admin_service_form.html", {
        "form": form,
        "service": service,
        "page_title": "Edit Layanan",
        "button_text": "Simpan Perubahan",
    })


@staff_member_required(login_url="staff_login")
@require_POST
def admin_service_delete(request, service_id):
    service = get_object_or_404(Service, id=service_id)
    service_name = service.name
    service.delete()
    messages.success(request, f'Layanan "{service_name}" berhasil dihapus.')
    return redirect("admin_services")


# =========================================================
# KELOLA PAKET
# =========================================================

@staff_member_required(login_url="staff_login")
def admin_packages(request):
    packages = Package.objects.all().order_by("display_order", "id")
    return render(request, "website/admin_packages.html", {
        "packages": packages,
        "total_packages": packages.count(),
    })


@staff_member_required(login_url="staff_login")
@require_http_methods(["GET", "POST"])
def admin_package_create(request):
    if request.method == "POST":
        form = PackageForm(request.POST)
        if form.is_valid():
            package = form.save()
            messages.success(request, f'Paket "{package.name}" berhasil ditambahkan.')
            return redirect("admin_packages")
    else:
        form = PackageForm()

    return render(request, "website/admin_package_form.html", {
        "form": form,
        "page_title": "Tambah Paket Baru",
        "button_text": "Simpan Paket",
        "is_edit": False,
    })


@staff_member_required(login_url="staff_login")
@require_http_methods(["GET", "POST"])
def admin_package_edit(request, package_id):
    package = get_object_or_404(Package, id=package_id)

    if request.method == "POST":
        form = PackageForm(request.POST, instance=package)
        if form.is_valid():
            package = form.save()
            messages.success(request, f'Paket "{package.name}" berhasil diperbarui.')
            return redirect("admin_packages")
    else:
        form = PackageForm(instance=package)

    return render(request, "website/admin_package_form.html", {
        "form": form,
        "package": package,
        "page_title": "Edit Paket",
        "button_text": "Simpan Perubahan",
        "is_edit": True,
    })


@staff_member_required(login_url="staff_login")
@require_POST
def admin_package_delete(request, package_id):
    package = get_object_or_404(Package, id=package_id)
    package_name = package.name
    package.delete()
    messages.success(request, f'Paket "{package_name}" berhasil dihapus!')
    return redirect("admin_packages")


# =========================================================
# KELOLA PORTOFOLIO
# =========================================================

@staff_member_required(login_url="staff_login")
def admin_portfolios(request):
    portfolios = Portfolio.objects.all().order_by("display_order", "id")
    return render(request, "website/admin_portfolios.html", {
        "portfolios": portfolios,
        "total_portfolios": portfolios.count(),
    })


@staff_member_required(login_url="staff_login")
@require_http_methods(["GET", "POST"])
def admin_portfolio_create(request):
    if request.method == "POST":
        form = PortfolioForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Portofolio berhasil ditambahkan!")
            return redirect("admin_portfolios")
    else:
        form = PortfolioForm()

    return render(request, "website/admin_portfolio_form.html", {
        "form": form,
        "page_title": "Tambah Portofolio",
    })


@staff_member_required(login_url="staff_login")
@require_http_methods(["GET", "POST"])
def admin_portfolio_edit(request, portfolio_id):
    portfolio = get_object_or_404(Portfolio, id=portfolio_id)

    if request.method == "POST":
        form = PortfolioForm(request.POST, request.FILES, instance=portfolio)
        if form.is_valid():
            form.save()
            messages.success(request, "Portofolio berhasil diperbarui!")
            return redirect("admin_portfolios")
    else:
        form = PortfolioForm(instance=portfolio)

    return render(request, "website/admin_portfolio_form.html", {
        "form": form,
        "portfolio": portfolio,
        "page_title": "Edit Portofolio",
    })


@staff_member_required(login_url="staff_login")
@require_POST
def admin_portfolio_delete(request, portfolio_id):
    portfolio = get_object_or_404(Portfolio, id=portfolio_id)
    portfolio_title = portfolio.title
    portfolio.delete()
    messages.success(request, f'Portofolio "{portfolio_title}" berhasil dihapus!')
    return redirect("admin_portfolios")


# =========================================================
# ARTIKEL PUBLIK
# =========================================================

def public_articles(request):
    articles = (
        Article.objects
        .filter(status="published")
        .select_related("category")
        .order_by("-published_at", "-created_at")
    )
    return render(request, "website/articles.html", {"articles": articles})


def public_article_detail(request, slug):
    article = get_object_or_404(Article, slug=slug, status="published")
    return render(request, "website/article_detail.html", {
        "article": article,
        "is_preview": False,
    })



# =========================================================
# HALAMAN UTAMA
# =========================================================

@ensure_csrf_cookie
def home(request):
    articles = (
        Article.objects
        .filter(status="published")
        .select_related("category")
        .order_by("-created_at")[:3]
    )

    services = (
        Service.objects
        .filter(is_active=True)
        .order_by("display_order", "id")
    )

    packages = (
        Package.objects
        .filter(is_active=True)
        .order_by("display_order", "id")
    )

    portfolios = (
        Portfolio.objects
        .filter(is_active=True)
        .order_by("display_order", "id")
    )

    about = AboutContent.objects.first()

    faqs = FAQ.objects.filter(
        is_active=True
    ).order_by("display_order", "id")

    # Memeriksa pesanan ketika pelanggan kembali dari Midtrans.
    payment_order = None

    if request.GET.get("payment") == "return":
        order_reference = request.GET.get("order", "").strip()

        if order_reference:
            payment_order = Order.objects.filter(
                reference=order_reference
            ).first()

    return render(request, "website/index.html", {
        "articles": articles,
        "services": services,
        "packages": packages,
        "portfolios": portfolios,
        "about": about,
        "faqs": faqs,
        "payment_order": payment_order,
    })


# =========================================================
# NOTIFIKASI PEMBAYARAN MIDTRANS
# =========================================================

@csrf_exempt
@require_POST
def midtrans_webhook(request):
    try:
        data = json.loads(request.body)

        order_id = data.get("order_id")
        status_code = data.get("status_code")
        gross_amount = data.get("gross_amount")
        signature_key = data.get("signature_key")
        transaction_status = data.get("transaction_status")

        if not all([
            order_id,
            status_code,
            gross_amount,
            signature_key,
            transaction_status,
        ]):
            return JsonResponse({"error": "Notifikasi tidak lengkap."}, status=400)

        expected_signature = hashlib.sha512(
            (
                str(order_id)
                + str(status_code)
                + str(gross_amount)
                + settings.MIDTRANS_SERVER_KEY
            ).encode("utf-8")
        ).hexdigest()

        if not hmac.compare_digest(expected_signature, str(signature_key)):
            print("WEBHOOK DEBUG: Signature tidak cocok")
            print("Order ID:", order_id)
            print("Status Code:", status_code)
            print("Gross Amount:", gross_amount)
            return JsonResponse({"error": "Signature tidak valid."}, status=403)

        order = Order.objects.get(reference=order_id)

        if int(float(gross_amount)) != order.total:
            return JsonResponse({"error": "Nominal pembayaran tidak sesuai."}, status=400)

        if transaction_status in ["settlement", "capture"]:
            if order.payment_status != "SUCCESS":
                order.payment_status = "SUCCESS"
                order.paid_at = timezone.now()
                order.save(update_fields=["payment_status", "paid_at"])

        elif transaction_status in ["deny", "cancel", "expire"]:
            if order.payment_status != "SUCCESS":
                order.payment_status = (
                    "CANCELLED"
                    if transaction_status in ["cancel", "expire"]
                    else "FAILED"
                )
                order.save(update_fields=["payment_status"])

        return JsonResponse({"message": "Notifikasi berhasil diproses."})

    except Order.DoesNotExist:
        return JsonResponse({"error": "Pesanan tidak ditemukan."}, status=404)
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return JsonResponse({"error": "Data notifikasi tidak valid."}, status=400)
    except Exception as e:
        print("ERROR MIDTRANS WEBHOOK:", repr(e))
        return JsonResponse({"error": "Terjadi kesalahan pada server."}, status=500)


# =========================================================
# HALAMAN DATA PESANAN ADMIN
# =========================================================

@staff_member_required(login_url="staff_login")
def admin_orders(request):
    orders = Order.objects.all().order_by("-created_at")

    for order in orders:
        order.total_display = f"{order.total:,.0f}".replace(",", ".")

    return render(request, "website/admin_orders.html", {
        "orders": orders,
        "total_orders": orders.count(),
    })


# =========================================================
# KELOLA HASIL PESANAN
# =========================================================

@staff_member_required(login_url="staff_login")
def admin_deliverables(request):
    orders = (
        Order.objects
        .all()
        .prefetch_related("deliverables")
        .order_by("-created_at")
    )

    for order in orders:
        order.total_display = f"{order.total:,.0f}".replace(",", ".")

    return render(
        request,
        "website/admin_deliverables.html",
        {
            "orders": orders,
            "total_orders": orders.count(),
        }
    )


@staff_member_required(login_url="staff_login")
@require_http_methods(["GET", "POST"])
def admin_deliverable_manage(request, order_id):
    order = get_object_or_404(Order, id=order_id)

    if request.method == "POST":
        action = request.POST.get("action")

        # UPDATE STATUS PESANAN
        if action == "update_status":
            new_status = request.POST.get("status")

            if new_status in dict(Order.STATUS_CHOICES):
                order.status = new_status
                order.save(update_fields=["status"])
                messages.success(
                    request,
                    "Status pesanan berhasil diperbarui."
                )
            else:
                messages.error(request, "Status pesanan tidak valid.")

        # UPLOAD HASIL PEKERJAAN
        elif action == "upload_files":
            uploaded_files = request.FILES.getlist("files")
            title = request.POST.get("title", "").strip()
            note = request.POST.get("note", "").strip()

            if not uploaded_files:
                messages.error(request, "Pilih minimal satu file untuk diunggah.")
            else:
                for uploaded_file in uploaded_files:
                    OrderDeliverable.objects.create(
                        order=order,
                        title=title or uploaded_file.name,
                        file=uploaded_file,
                        note=note,
                    )

                messages.success(
                    request,
                    f"{len(uploaded_files)} file berhasil diunggah."
                )

        return redirect(
            "admin_deliverable_manage",
            order_id=order.id
        )

    deliverables = order.deliverables.all()

    return render(
        request,
        "website/admin_deliverable_manage.html",
        {
            "order": order,
            "deliverables": deliverables,
            "status_choices": Order.STATUS_CHOICES,
        }
    )


# =========================================================
# HALAMAN DATA KONSULTASI ADMIN
# =========================================================

@staff_member_required(login_url="staff_login")
def admin_consultations(request):
    consultations = Consultation.objects.all().order_by("-created_at")
    return render(request, "website/admin_consultations.html", {
        "consultations": consultations,
        "total_consultations": consultations.count(),
    })


@staff_member_required(login_url="staff_login")
@require_POST
def update_consultation_status(request, consultation_id):
    consultation = get_object_or_404(Consultation, id=consultation_id)
    new_status = request.POST.get("status")

    if new_status in dict(Consultation.STATUS_CHOICES):
        consultation.status = new_status
        consultation.save(update_fields=["status"])
        messages.success(request, "Status konsultasi berhasil diperbarui.")
    else:
        messages.error(request, "Status konsultasi tidak valid.")

    return redirect("admin_consultations")

# =========================================================
# PERCAKAPAN KONSULTASI ADMIN
# =========================================================

@staff_member_required(login_url="staff_login")
def admin_consultation_detail(request, consultation_id):
    consultation = get_object_or_404(
        Consultation,
        id=consultation_id
    )

    conversation = consultation.messages.select_related(
        "sender"
    ).all()

    if request.method == "POST":
        message_text = request.POST.get("message", "").strip()

        if not message_text:
            messages.error(request, "Balasan tidak boleh kosong.")
        else:
            ConsultationMessage.objects.create(
                consultation=consultation,
                sender=request.user,
                sender_role="admin",
                message=message_text
            )

            if consultation.status == "Menunggu ditinjau":
                consultation.status = "Sedang ditindaklanjuti"
                consultation.save(update_fields=["status"])

            messages.success(request, "Balasan berhasil dikirim.")
            return redirect(
                "admin_consultation_detail",
                consultation_id=consultation.id
            )

    return render(request, "website/admin_consultation_detail.html", {
        "consultation": consultation,
        "conversation": conversation,
    })


# =========================================================
# KONSULTASI SAYA - PENGGUNA
# =========================================================

@login_required
def user_consultations(request):
    if request.user.is_staff:
        return redirect("admin_consultations")

    if not request.user.email:
        messages.warning(
            request,
            "Lengkapi email akun terlebih dahulu untuk melihat konsultasi."
        )
        return redirect("user_dashboard")

    consultations = Consultation.objects.filter(
        email__iexact=request.user.email
    ).order_by("-created_at")

    return render(request, "website/user_consultations.html", {
        "consultations": consultations,
    })


@login_required
def user_consultation_detail(request, consultation_id):
    if request.user.is_staff:
        return redirect("admin_consultations")

    if not request.user.email:
        messages.warning(
            request,
            "Lengkapi email akun terlebih dahulu."
        )
        return redirect("user_dashboard")

    consultation = get_object_or_404(
        Consultation,
        id=consultation_id,
        email__iexact=request.user.email
    )

    if request.method == "POST":
        message_text = request.POST.get("message", "").strip()

        if not message_text:
            messages.error(request, "Pesan tidak boleh kosong.")
        else:
            ConsultationMessage.objects.create(
                consultation=consultation,
                sender=request.user,
                sender_role="user",
                message=message_text
            )

            messages.success(request, "Pesan berhasil dikirim.")
            return redirect(
                "user_consultation_detail",
                consultation_id=consultation.id
            )

    conversation = consultation.messages.select_related(
        "sender"
    ).all()

    return render(request, "website/user_consultation_detail.html", {
        "consultation": consultation,
        "conversation": conversation,
    })

# =========================================================
# LOGIN DAN LOGOUT ADMIN
# =========================================================

def staff_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("dashboard")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        user = authenticate(request, username=username, password=password)

        if user is not None and user.is_staff:
            login(request, user)
            return redirect("dashboard")

        messages.error(
            request,
            "Username atau password salah, atau akun bukan admin.",
        )

    return render(request, "registration/staff_login.html")


def staff_logout(request):
    logout(request)
    return redirect("staff_login")


# =========================================================
# DASHBOARD ADMIN SOCIALYZE
# =========================================================

@user_passes_test(
    lambda user: user.is_authenticated and user.is_staff,
    login_url="staff_login",
)
def dashboard(request):
    orders = Order.objects.all().order_by("-created_at")
    consultations = Consultation.objects.all().order_by("-created_at")

    total_orders = orders.count()
    total_consultations = consultations.count()

    pending_orders = orders.filter(status="Menunggu konfirmasi").count()
    pending_consultations = consultations.filter(status="Menunggu ditinjau").count()

    revenue = orders.filter(payment_status="SUCCESS").aggregate(
        total=Sum("total")
    )["total"] or 0

    revenue_display = f"{revenue:,.0f}".replace(",", ".")

    context = {
        "orders": orders,
        "consultations": consultations,
        "total_orders": total_orders,
        "total_consultations": total_consultations,
        "pending_orders": pending_orders,
        "pending_consultations": pending_consultations,
        "revenue_display": revenue_display,
    }

    return render(request, "website/admin.html", context)


# ==========================================
# KELOLA TENTANG SOCIALYZE
# ==========================================

@staff_member_required(login_url="staff_login")
def admin_about(request):
    about, created = AboutContent.objects.get_or_create(pk=1)

    if request.method == "POST":
        form = AboutContentForm(request.POST, instance=about)

        if form.is_valid():
            form.save()
            messages.success(request, "Konten Tentang berhasil diperbarui.")
            return redirect("admin_about")
    else:
        form = AboutContentForm(instance=about)

    return render(request, "website/admin_about.html", {
        "form": form,
        "about": about,
    })


# ==========================================
# KELOLA FAQ
# ==========================================

@staff_member_required(login_url="staff_login")
def admin_faqs(request):
    faqs = FAQ.objects.all().order_by("display_order", "id")

    return render(request, "website/admin_faqs.html", {
        "faqs": faqs,
        "total_faqs": faqs.count(),
    })


@staff_member_required(login_url="staff_login")
def admin_faq_create(request):
    if request.method == "POST":
        form = FAQForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, "FAQ berhasil ditambahkan.")
            return redirect("admin_faqs")
    else:
        form = FAQForm()

    return render(request, "website/admin_faq_form.html", {
        "form": form,
        "page_title": "Tambah FAQ",
    })


@staff_member_required(login_url="staff_login")
def admin_faq_edit(request, faq_id):
    faq = get_object_or_404(FAQ, id=faq_id)

    if request.method == "POST":
        form = FAQForm(request.POST, instance=faq)

        if form.is_valid():
            form.save()
            messages.success(request, "FAQ berhasil diperbarui.")
            return redirect("admin_faqs")
    else:
        form = FAQForm(instance=faq)

    return render(request, "website/admin_faq_form.html", {
        "form": form,
        "page_title": "Edit FAQ",
        "faq": faq,
    })


@staff_member_required(login_url="staff_login")
@require_POST
def admin_faq_delete(request, faq_id):
    faq = get_object_or_404(FAQ, id=faq_id)
    faq.delete()
    messages.success(request, "FAQ berhasil dihapus.")
    return redirect("admin_faqs")


@login_required
@require_GET
def download_order_deliverable(request, deliverable_id):
    if request.user.is_staff:
        return redirect('dashboard')

    deliverable = get_object_or_404(
        OrderDeliverable.objects.select_related('order'),
        id=deliverable_id,
        order__email__iexact=request.user.email,
    )

    if not deliverable.file:
        return HttpResponseBadRequest('File tidak tersedia.')

    return FileResponse(
        deliverable.file.open('rb'),
        as_attachment=True,
        filename=deliverable.file.name.split('/')[-1],
    )
