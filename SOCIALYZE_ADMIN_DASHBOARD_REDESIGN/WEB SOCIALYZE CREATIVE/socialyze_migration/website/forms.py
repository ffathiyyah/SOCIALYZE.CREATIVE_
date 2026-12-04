
import bleach

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.utils.text import slugify
from django.utils import timezone

from .models import (
    UserProfile,
    Service,
    Article,
    ArticleCategory,
    Package,
    Portfolio,
    AboutContent,
    FAQ,
)

User = get_user_model()


class RegisterForm(UserCreationForm):
    username = forms.CharField(
        max_length=150,
        required=True,
        label='Nama Pengguna',
        widget=forms.TextInput(attrs={
            'placeholder': 'Masukkan nama pengguna'
        })
    )

    email = forms.EmailField(
        required=True,
        label='Email',
        widget=forms.EmailInput(attrs={
            'placeholder': 'Masukkan email'
        })
    )

    password1 = forms.CharField(
        required=True,
        label='Kata Sandi',
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Masukkan kata sandi'
        })
    )

    password2 = forms.CharField(
        required=True,
        label='Konfirmasi Kata Sandi',
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Konfirmasi kata sandi'
        })
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Email sudah digunakan.')

        return email


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email')
        labels = {
            'first_name': 'Nama depan',
            'last_name': 'Nama belakang',
            'email': 'Email'
        }


class UserProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ('phone',)
        labels = {
            'phone': 'Nomor telepon / WhatsApp'
        }


class ServiceForm(forms.ModelForm):
    class Meta:
        model = Service
        fields = [
            'name',
            'category_label',
            'icon',
            'description',
            'is_active',
            'display_order',
        ]

        labels = {
            'name': 'Nama layanan',
            'category_label': 'Kategori layanan',
            'icon': 'Ikon layanan',
            'description': 'Deskripsi layanan',
            'is_active': 'Tampilkan layanan',
            'display_order': 'Urutan tampilan',
        }

        widgets = {
            'name': forms.TextInput(attrs={
                'placeholder': 'Contoh: Branding & Visual Identity'
            }),
            'category_label': forms.TextInput(attrs={
                'placeholder': 'Contoh: 01 / BRAND'
            }),
            'icon': forms.TextInput(attrs={
                'placeholder': 'Contoh: ✳'
            }),
            'description': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': 'Masukkan deskripsi layanan'
            }),
            'display_order': forms.NumberInput(attrs={
                'min': 0
            }),
        }


class ArticleForm(forms.ModelForm):

    class Meta:
        model = Article

        fields = [
            'title',
            'excerpt',
            'body',
            'uploaded_image',
            'category',
            'author',
            'published_at',
            'status',
        ]

        labels = {
            'title': 'Judul artikel',
            'excerpt': 'Ringkasan artikel',
            'body': 'Isi artikel',
            'uploaded_image': 'Thumbnail artikel',
            'category': 'Kategori artikel',
            'author': 'Nama penulis',
            'published_at': 'Tanggal publikasi',
            'status': 'Status artikel',
        }

        widgets = {
            'title': forms.TextInput(attrs={
                'placeholder': 'Masukkan judul artikel'
            }),

            'excerpt': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'Tuliskan ringkasan singkat artikel'
            }),

            'body': forms.Textarea(attrs={
                'rows': 15,
                'placeholder': 'Tuliskan isi lengkap artikel di sini...',
                'class': 'article-editor'
            }),

            'uploaded_image': forms.ClearableFileInput(attrs={
                'accept': 'image/*'
            }),

            'category': forms.Select(),

            'author': forms.TextInput(attrs={
                'placeholder': 'Contoh: Socialyze Team'
            }),

            'published_at': forms.DateTimeInput(
                format='%Y-%m-%dT%H:%M',
                attrs={
                    'type': 'datetime-local'
                }
            ),

            'status': forms.Select(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['category'].queryset = ArticleCategory.objects.all()
        self.fields['category'].empty_label = 'Pilih kategori'

        self.fields['uploaded_image'].required = False

        self.fields['published_at'].required = False
        self.fields['published_at'].input_formats = [
            '%Y-%m-%dT%H:%M'
        ]

        self.fields['author'].initial = (
            self.instance.author
            if self.instance and self.instance.pk
            else 'Socialyze Team'
        )

    def clean_title(self):
        title = self.cleaned_data['title'].strip()

        if not title:
            raise forms.ValidationError(
                'Judul artikel wajib diisi.'
            )

        return title

    # Membersihkan HTML pada isi artikel.
    def clean_body(self):
        body = self.cleaned_data.get('body', '')

        allowed_tags = [
            'p', 'br',
            'h2', 'h3', 'h4',
            'strong', 'b',
            'em', 'i',
            'u',
            'ul', 'ol', 'li',
            'blockquote',
            'a',
        ]

        allowed_attributes = {
            'a': ['href', 'title', 'target', 'rel'],
        }

        return bleach.clean(
            body,
            tags=allowed_tags,
            attributes=allowed_attributes,
            protocols=['http', 'https', 'mailto'],
            strip=True
        )

    def clean_uploaded_image(self):
        image = self.cleaned_data.get('uploaded_image')

        if image and image.size > 5 * 1024 * 1024:
            raise forms.ValidationError(
                'Ukuran gambar maksimal 5 MB.'
            )

        return image

    def save(self, commit=True):
        article = super().save(commit=False)

        # Membuat slug otomatis berdasarkan judul.
        base_slug = slugify(article.title) or 'artikel'
        slug = base_slug
        counter = 1

        while Article.objects.filter(slug=slug).exclude(
            pk=article.pk
        ).exists():
            counter += 1
            suffix = f'-{counter}'
            slug = f'{base_slug[:200-len(suffix)]}{suffix}'

        article.slug = slug

        now = timezone.now()

        if not article.pk:
            article.created_at = now

        article.updated_at = now

        if article.status == 'published' and not article.published_at:
            article.published_at = now

        if commit:
            article.save()
            self.save_m2m()

        return article


class PackageForm(forms.ModelForm):

    main_features = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'rows': 5,
            'placeholder': 'Masukkan satu fitur per baris'
        })
    )

    detail_features = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'rows': 7,
            'placeholder': 'Masukkan satu fitur per baris'
        })
    )

    class Meta:
        model = Package
        fields = [
            'label',
            'name',
            'description',
            'price',
            'price_period',
            'main_features',
            'detail_features',
            'is_featured',
            'is_active',
            'display_order',
        ]

        labels = {
            'label': 'Label paket',
            'name': 'Nama paket',
            'description': 'Deskripsi paket',
            'price': 'Harga paket',
            'price_period': 'Periode harga',
            'main_features': 'Fitur utama',
            'detail_features': 'Fitur tambahan',
            'is_featured': 'Tandai sebagai paket populer',
            'is_active': 'Tampilkan paket',
            'display_order': 'Urutan tampilan',
        }

        widgets = {
            'label': forms.TextInput(attrs={
                'placeholder': 'Contoh: STARTER BRANDING'
            }),
            'name': forms.TextInput(attrs={
                'placeholder': 'Contoh: Paket Starter Branding'
            }),
            'description': forms.Textarea(attrs={
                'rows': 3
            }),
            'price': forms.NumberInput(attrs={
                'min': 0
            }),
            'price_period': forms.TextInput(attrs={
                'placeholder': 'Contoh: / project atau / bulan'
            }),
            'display_order': forms.NumberInput(attrs={
                'min': 0
            }),
        }

    def clean_main_features(self):
        value = self.cleaned_data.get('main_features', '')
        return [
            item.strip()
            for item in value.splitlines()
            if item.strip()
        ]

    def clean_detail_features(self):
        value = self.cleaned_data.get('detail_features', '')
        return [
            item.strip()
            for item in value.splitlines()
            if item.strip()
        ]


class PortfolioForm(forms.ModelForm):
    class Meta:
        model = Portfolio
        fields = [
            'title',
            'category',
            'year',
            'description',
            'image',
            'project_url',
            'is_active',
            'display_order',
        ]

        labels = {
            'title': 'Nama proyek',
            'category': 'Kategori portofolio',
            'year': 'Tahun proyek',
            'description': 'Deskripsi proyek',
            'image': 'Gambar portofolio',
            'project_url': 'Link proyek',
            'is_active': 'Tampilkan portofolio',
            'display_order': 'Urutan tampilan',
        }

        widgets = {
            'title': forms.TextInput(attrs={
                'placeholder': 'Contoh: Bold Identity'
            }),
            'category': forms.TextInput(attrs={
                'placeholder': 'Contoh: Branding'
            }),
            'year': forms.TextInput(attrs={
                'placeholder': '2026'
            }),
            'description': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': 'Ceritakan proyek ini'
            }),
            'image': forms.ClearableFileInput(attrs={
                'accept': 'image/*'
            }),
            'project_url': forms.URLInput(attrs={
                'placeholder': 'https://contoh.com'
            }),
            'display_order': forms.NumberInput(attrs={
                'min': 0
            }),
        }

    def clean_image(self):
        image = self.cleaned_data.get('image')

        if image and image.size > 5 * 1024 * 1024:
            raise forms.ValidationError(
                'Ukuran gambar maksimal 5 MB.'
            )

        return image


class AboutContentForm(forms.ModelForm):
    class Meta:
        model = AboutContent
        fields = [
            'eyebrow',
            'title',
            'description',
            'button_text',
            'button_url',
        ]

        labels = {
            'eyebrow': 'Label kecil',
            'title': 'Judul Tentang',
            'description': 'Deskripsi Socialyze',
            'button_text': 'Teks tombol',
            'button_url': 'Link tombol',
        }

        widgets = {
            'eyebrow': forms.TextInput(attrs={
                'placeholder': 'A LITTLE ABOUT US'
            }),
            'title': forms.TextInput(attrs={
                'placeholder': 'Creative minds. Real connection.'
            }),
            'description': forms.Textarea(attrs={
                'rows': 5
            }),
            'button_text': forms.TextInput(),
            'button_url': forms.TextInput(attrs={
                'placeholder': '#contact'
            }),
        }


class FAQForm(forms.ModelForm):
    class Meta:
        model = FAQ
        fields = [
            'question',
            'answer',
            'display_order',
            'is_active',
        ]

        labels = {
            'question': 'Pertanyaan',
            'answer': 'Jawaban',
            'display_order': 'Urutan tampil',
            'is_active': 'Tampilkan FAQ',
        }

        widgets = {
            'question': forms.TextInput(attrs={
                'placeholder': 'Masukkan pertanyaan'
            }),
            'answer': forms.Textarea(attrs={
                'rows': 5,
                'placeholder': 'Masukkan jawaban'
            }),
            'display_order': forms.NumberInput(attrs={
                'min': 0
            }),
        }
