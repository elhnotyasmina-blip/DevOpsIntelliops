<?php

namespace App\Modules\Users\Notifications;

use Illuminate\Notifications\Messages\MailMessage;
use Illuminate\Notifications\Notification;

class UserInvitationNotification extends Notification
{
    public function __construct(
        private readonly string $token,
    ) {}

    /**
     * @return array<int, string>
     */
    public function via(object $notifiable): array
    {
        return ['mail'];
    }

    public function toMail(object $notifiable): MailMessage
    {
        $url = rtrim(config('app.frontend_url'), '/')
            .'/'.ltrim(config('app.frontend_activation_path'), '/')
            .'?'.http_build_query([
                'token' => $this->token,
            ]);

        return (new MailMessage)
            ->subject('IntelliOps - Account invitation')
            ->greeting('Welcome to IntelliOps!')
            ->line('An administrator has invited you to join IntelliOps.')
            ->line('Activate your account and choose your password.')
            ->action('Activate account', $url)
            ->line('This invitation link expires in 24 hours.')
            ->line('If you were not expecting this invitation, you can ignore this email.');
    }
}
