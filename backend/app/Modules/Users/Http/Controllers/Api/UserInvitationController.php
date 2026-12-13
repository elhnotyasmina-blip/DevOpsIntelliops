<?php

namespace App\Modules\Users\Http\Controllers\Api;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Http\Requests\ActivateUserRequest;
use App\Modules\Users\Http\Requests\InviteUserRequest;
use App\Modules\Users\Http\Requests\ManageInvitationRequest;
use App\Modules\Users\Http\Resources\UserDetailResource;
use App\Modules\Users\Models\User;
use App\Modules\Users\Notifications\UserInvitationNotification;
use App\Modules\Users\Services\UserActivationService;
use App\Modules\Users\Services\UserInvitationService;
use Illuminate\Database\UniqueConstraintViolationException;
use Illuminate\Http\JsonResponse;
use Illuminate\Validation\ValidationException;
use Symfony\Component\Mailer\Exception\TransportExceptionInterface;

class UserInvitationController
{
    public function __construct(
        private readonly UserInvitationService $invitationService,
        private readonly UserActivationService $activationService,
    ) {}

    public function store(InviteUserRequest $request): JsonResponse
    {
        $admin = $request->user();

        abort_unless($admin instanceof User, 401);

        try {
            $result = $this->invitationService->invite(
                $request->validated('name'),
                $request->validated('email'),
                Role::from($request->validated('role')),
                $admin,
                $request,
            );
        } catch (UniqueConstraintViolationException $exception) {
            if (! User::query()
                ->where('email', $request->validated('email'))
                ->exists()) {
                throw $exception;
            }

            throw ValidationException::withMessages([
                'email' => ['The email has already been taken.'],
            ]);
        }

        $user = $result['user'];
        $emailSent = $this->sendInvitation($user, $result['token']);

        $user->load('creator');

        return response()->json([
            'message' => $emailSent
                ? 'User invited successfully.'
                : 'User created, but the invitation email could not be sent.',
            'data' => (new UserDetailResource($user))->resolve($request),
            'invitation_sent' => $emailSent,
        ], 201);
    }

    public function activate(ActivateUserRequest $request): JsonResponse
    {
        $activated = $this->activationService->activate(
            $request->validated('token'),
            $request->validated('password'),
            $request,
        );

        if (! $activated) {
            return response()->json([
                'message' => 'Invalid or expired invitation token.',
            ], 422);
        }

        return response()->json([
            'message' => 'Account activated successfully.',
        ], 200);
    }

    public function resend(
        ManageInvitationRequest $request,
        string $user,
    ): JsonResponse {
        $admin = $request->user();

        abort_unless($admin instanceof User, 401);

        $result = $this->invitationService->resend(
            $user,
            $admin,
            $request,
        );

        $target = $result['user'];
        $emailSent = $this->sendInvitation($target, $result['token']);

        $target->load('creator');

        return response()->json([
            'message' => $emailSent
                ? 'Invitation resent successfully.'
                : 'Invitation renewed, but the email could not be sent.',
            'data' => (new UserDetailResource($target))->resolve($request),
            'invitation_sent' => $emailSent,
        ], 200);
    }

    public function cancel(
        ManageInvitationRequest $request,
        string $user,
    ): JsonResponse {
        $admin = $request->user();

        abort_unless($admin instanceof User, 401);

        $target = $this->invitationService->cancel(
            $user,
            $admin,
            $request,
        );

        $target->load('creator');

        return response()->json([
            'message' => 'Invitation cancelled successfully.',
            'data' => (new UserDetailResource($target))->resolve($request),
        ], 200);
    }

    private function sendInvitation(User $user, string $token): bool
    {
        try {
            $user->notify(new UserInvitationNotification($token));

            return true;
        } catch (TransportExceptionInterface) {
            return false;
        }
    }
}
