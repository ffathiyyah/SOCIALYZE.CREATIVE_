
from django.urls import path
from . import views

urlpatterns = [
    # HALAMAN UTAMA
    path('', views.home, name='home'),
    path('artikel/', views.public_articles, name='public_articles'),
    path(
        'artikel/<slug:slug>/',
        views.public_article_detail,
        name='public_article_detail'
    ),
      # KELOLA PAKET
    path('dashboard/packages/', views.admin_packages, name='admin_packages'),
    path('dashboard/packages/add/', views.admin_package_create, name='admin_package_create'),
    path('dashboard/packages/<int:package_id>/edit/', views.admin_package_edit, name='admin_package_edit'),
    path('dashboard/packages/<int:package_id>/delete/', views.admin_package_delete, name='admin_package_delete'),

    # ==========================================
    # KELOLA PORTOFOLIO
    # ==========================================

    path('dashboard/portfolios/', views.admin_portfolios, name='admin_portfolios'),
    path('dashboard/portfolios/add/', views.admin_portfolio_create, name='admin_portfolio_create'),
    path('dashboard/portfolios/<int:portfolio_id>/edit/', views.admin_portfolio_edit, name='admin_portfolio_edit'),
    path('dashboard/portfolios/<int:portfolio_id>/delete/', views.admin_portfolio_delete, name='admin_portfolio_delete'),

        # ==========================================
    # KELOLA TENTANG
    # ==========================================
    path('dashboard/about/', views.admin_about, name='admin_about'),

    # ==========================================
    # KELOLA FAQ
    # ==========================================
    path('dashboard/faqs/', views.admin_faqs, name='admin_faqs'),
    path('dashboard/faqs/add/', views.admin_faq_create, name='admin_faq_create'),
    path('dashboard/faqs/<int:faq_id>/edit/', views.admin_faq_edit, name='admin_faq_edit'),
    path('dashboard/faqs/<int:faq_id>/delete/', views.admin_faq_delete, name='admin_faq_delete'),

    # AUTENTIKASI
    path('register/', views.register, name='register'),
    path('login/', views.user_login, name='user_login'),
    path('logout/', views.staff_logout, name='staff_logout'),
    path('staff-login/', views.staff_login, name='staff_login'),

    # DASHBOARD ADMIN
    path('dashboard/', views.dashboard, name='dashboard'),
    path('dashboard/orders/', views.admin_orders, name='admin_orders'),
    path('dashboard/consultations/', views.admin_consultations, name='admin_consultations'),
    path(
    'dashboard/consultations/<int:consultation_id>/status/',
    views.update_consultation_status,
    name='update_consultation_status'
    ),
    path(
    'dashboard/consultations/<int:consultation_id>/',
    views.admin_consultation_detail,
    name='admin_consultation_detail'
    ),
    

    # KELOLA ARTIKEL
    path(
        'dashboard/articles/',
        views.admin_articles,
        name='admin_articles'
    ),
    path(
        'dashboard/articles/add/',
        views.admin_article_create,
        name='admin_article_create'
    ),
    path(
        'dashboard/articles/<int:article_id>/edit/',
        views.admin_article_edit,
        name='admin_article_edit'
    ),
    path(
        'dashboard/articles/<int:article_id>/preview/',
        views.admin_article_preview,
        name='admin_article_preview'
    ),
    path(
        'dashboard/articles/<int:article_id>/publish/',
        views.admin_article_publish,
        name='admin_article_publish'
    ),
    path(
        'dashboard/articles/<int:article_id>/unpublish/',
        views.admin_article_unpublish,
        name='admin_article_unpublish'
    ),
    path(
        'dashboard/articles/<int:article_id>/delete/',
        views.admin_article_delete,
        name='admin_article_delete'
    ),

    # KELOLA LAYANAN
    path(
        'dashboard/services/',
        views.admin_services,
        name='admin_services'
    ),
    path(
        'dashboard/services/add/',
        views.admin_service_create,
        name='admin_service_create'
    ),
    path(
        'dashboard/services/<int:service_id>/edit/',
        views.admin_service_edit,
        name='admin_service_edit'
    ),
    path(
        'dashboard/services/<int:service_id>/delete/',
        views.admin_service_delete,
        name='admin_service_delete'
    ),

    # DASHBOARD PENGGUNA
    path('my-dashboard/', views.user_dashboard, name='user_dashboard'),
    path(
    'my-dashboard/download/<int:deliverable_id>/',
    views.download_order_deliverable,
    name='download_order_deliverable'
),
path(
    'my-dashboard/consultations/',
    views.user_consultations,
    name='user_consultations'
),
path(
    'my-dashboard/consultations/<int:consultation_id>/',
    views.user_consultation_detail,
    name='user_consultation_detail'
),

    # PROFIL ADMIN
    path('admin-profile/', views.admin_profile, name='admin_profile'),

    # API PESANAN
path('api/orders/', views.orders_api, name='orders_api'),

path(
    'api/midtrans/notification/',
    views.midtrans_webhook,
    name='midtrans_webhook'
),

path(
    'api/orders/<int:order_id>/',
    views.order_detail_api,
    name='order_detail_api'
),

    # API KONSULTASI
    path(
        'api/consultations/',
        views.submit_consultation,
        name='consultations_api'
    ),
    path(
        'api/admin/consultations/',
        views.consultations_api,
        name='admin_consultations_api'
    ),

    # PENGELOLAAN PESANAN
    path(
        'dashboard/deliverables/',
        views.admin_deliverables,
        name='admin_deliverables'
    ),
    path(
        'dashboard/orders/<int:order_id>/deliverables/',
        views.admin_deliverable_manage,
        name='admin_deliverable_manage'
    ),

    path(
        'dashboard/orders/<int:order_id>/status/',
        views.update_order_status,
        name='update_order_status'
    ),
    path(
        'dashboard/orders/<int:order_id>/delete/',
        views.delete_order,
        name='delete_order'
    ),
]

 