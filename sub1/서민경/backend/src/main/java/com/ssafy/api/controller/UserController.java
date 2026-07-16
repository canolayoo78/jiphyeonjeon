package com.ssafy.api.controller;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.ssafy.api.request.UserRegisterPostReq;
import com.ssafy.api.request.UserUpdatePatchReq;
import com.ssafy.api.response.UserRes;
import com.ssafy.api.service.UserService;
import com.ssafy.common.auth.SsafyUserDetails;
import com.ssafy.common.model.response.BaseResponseBody;
import com.ssafy.db.entity.User;

import io.swagger.annotations.Api;
import io.swagger.annotations.ApiOperation;
import io.swagger.annotations.ApiParam;
import io.swagger.annotations.ApiResponse;
import io.swagger.annotations.ApiResponses;
import springfox.documentation.annotations.ApiIgnore;

@Api(value = "User API", tags = {"User"})
@RestController
@RequestMapping("/api/v1/users")
public class UserController {
    @Autowired
    UserService userService;

    @PostMapping
    @ApiOperation(value = "Register", notes = "Create a new user.")
    @ApiResponses({
        @ApiResponse(code = 201, message = "Success"),
        @ApiResponse(code = 409, message = "Duplicated user id"),
        @ApiResponse(code = 500, message = "Server error")
    })
    public ResponseEntity<? extends BaseResponseBody> register(
            @RequestBody @ApiParam(value = "Register request", required = true) UserRegisterPostReq registerInfo) {
        if (userService.existsByUserId(registerInfo.getUserId())) {
            return ResponseEntity.status(409).body(BaseResponseBody.of(409, "이미 존재하는 사용자 ID 입니다."));
        }

        userService.createUser(registerInfo);
        return ResponseEntity.status(201).body(BaseResponseBody.of(201, "Success"));
    }

    @GetMapping("/me")
    @ApiOperation(value = "My profile", notes = "Return the authenticated user's profile.")
    public ResponseEntity<UserRes> getUserInfo(@ApiIgnore Authentication authentication) {
        SsafyUserDetails userDetails = (SsafyUserDetails) authentication.getDetails();
        User user = userService.getUserByUserId(userDetails.getUsername());
        return ResponseEntity.ok(UserRes.of(user));
    }

    @GetMapping("/{userId}")
    @ApiOperation(value = "Check user id", notes = "Return 409 when the user id already exists.")
    public ResponseEntity<? extends BaseResponseBody> getUserByUserId(@PathVariable("userId") String userId) {
        if (userService.existsByUserId(userId)) {
            return ResponseEntity.status(409).body(BaseResponseBody.of(409, "이미 존재하는 사용자 ID 입니다."));
        }
        return ResponseEntity.ok(BaseResponseBody.of(200, "사용 가능한 아이디입니다."));
    }

    @PatchMapping("/{userId}")
    @ApiOperation(value = "Update user", notes = "Update the authenticated user's profile.")
    public ResponseEntity<? extends BaseResponseBody> updateUser(
            @ApiIgnore Authentication authentication,
            @PathVariable("userId") String userId,
            @RequestBody UserUpdatePatchReq updateInfo) {
        if (!isAuthenticatedUser(authentication, userId)) {
            return ResponseEntity.status(403).body(BaseResponseBody.of(403, "접근 권한이 없습니다."));
        }

        User user = userService.updateUser(userId, updateInfo);
        if (user == null) {
            return ResponseEntity.status(404).body(BaseResponseBody.of(404, "존재하지 않는 계정입니다."));
        }
        return ResponseEntity.ok(BaseResponseBody.of(200, "Success"));
    }

    @DeleteMapping("/{userId}")
    @ApiOperation(value = "Delete user", notes = "Delete the authenticated user and related data.")
    public ResponseEntity<? extends BaseResponseBody> deleteUser(
            @ApiIgnore Authentication authentication,
            @PathVariable("userId") String userId) {
        if (!isAuthenticatedUser(authentication, userId)) {
            return ResponseEntity.status(403).body(BaseResponseBody.of(403, "접근 권한이 없습니다."));
        }

        userService.deleteUser(userId);
        return ResponseEntity.status(204).body(BaseResponseBody.of(204, "Success"));
    }

    private boolean isAuthenticatedUser(Authentication authentication, String userId) {
        if (authentication == null || authentication.getDetails() == null) {
            return false;
        }
        SsafyUserDetails userDetails = (SsafyUserDetails) authentication.getDetails();
        return userId.equals(userDetails.getUsername());
    }
}
