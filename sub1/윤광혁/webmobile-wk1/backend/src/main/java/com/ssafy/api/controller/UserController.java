/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  io.swagger.annotations.Api
 *  io.swagger.annotations.ApiOperation
 *  io.swagger.annotations.ApiParam
 *  io.swagger.annotations.ApiResponse
 *  io.swagger.annotations.ApiResponses
 *  org.springframework.beans.factory.annotation.Autowired
 *  org.springframework.http.ResponseEntity
 *  org.springframework.security.core.Authentication
 *  org.springframework.web.bind.annotation.DeleteMapping
 *  org.springframework.web.bind.annotation.GetMapping
 *  org.springframework.web.bind.annotation.PatchMapping
 *  org.springframework.web.bind.annotation.PathVariable
 *  org.springframework.web.bind.annotation.PostMapping
 *  org.springframework.web.bind.annotation.RequestBody
 *  org.springframework.web.bind.annotation.RequestMapping
 *  org.springframework.web.bind.annotation.RestController
 *  springfox.documentation.annotations.ApiIgnore
 */
package com.ssafy.api.controller;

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
import springfox.documentation.annotations.ApiIgnore;

@Api(value="User API", tags={"User"})
@RestController
@RequestMapping(value={"/api/v1/users"})
public class UserController {
    @Autowired
    UserService userService;

    @PostMapping
    @ApiOperation(value="Register", notes="Create a new user.")
    @ApiResponses(value={@ApiResponse(code=201, message="Success"), @ApiResponse(code=409, message="Duplicated user id"), @ApiResponse(code=500, message="Server error")})
    public ResponseEntity<? extends BaseResponseBody> register(@RequestBody @ApiParam(value="Register request", required=true) UserRegisterPostReq registerInfo) {
        if (this.userService.existsByUserId(registerInfo.getUserId())) {
            return ResponseEntity.status((int)409).body(BaseResponseBody.of(409, "\uc774\ubbf8 \uc874\uc7ac\ud558\ub294 \uc0ac\uc6a9\uc790 ID \uc785\ub2c8\ub2e4."));
        }
        this.userService.createUser(registerInfo);
        return ResponseEntity.status((int)201).body(BaseResponseBody.of(201, "Success"));
    }

    @GetMapping(value={"/me"})
    @ApiOperation(value="My profile", notes="Return the authenticated user's profile.")
    public ResponseEntity<UserRes> getUserInfo(@ApiIgnore Authentication authentication) {
        SsafyUserDetails userDetails = (SsafyUserDetails)authentication.getDetails();
        User user = this.userService.getUserByUserId(userDetails.getUsername());
        return ResponseEntity.ok(UserRes.of(user));
    }

    @GetMapping(value={"/{userId}"})
    @ApiOperation(value="Check user id", notes="Return 409 when the user id already exists.")
    public ResponseEntity<? extends BaseResponseBody> getUserByUserId(@PathVariable(value="userId") String userId) {
        if (this.userService.existsByUserId(userId)) {
            return ResponseEntity.status((int)409).body(BaseResponseBody.of(409, "\uc774\ubbf8 \uc874\uc7ac\ud558\ub294 \uc0ac\uc6a9\uc790 ID \uc785\ub2c8\ub2e4."));
        }
        return ResponseEntity.ok(BaseResponseBody.of(200, "\uc0ac\uc6a9 \uac00\ub2a5\ud55c \uc544\uc774\ub514\uc785\ub2c8\ub2e4."));
    }

    @PatchMapping(value={"/{userId}"})
    @ApiOperation(value="Update user", notes="Update the authenticated user's profile.")
    public ResponseEntity<? extends BaseResponseBody> updateUser(@ApiIgnore Authentication authentication, @PathVariable(value="userId") String userId, @RequestBody UserUpdatePatchReq updateInfo) {
        if (!this.isAuthenticatedUser(authentication, userId)) {
            return ResponseEntity.status((int)403).body(BaseResponseBody.of(403, "\uc811\uadfc \uad8c\ud55c\uc774 \uc5c6\uc2b5\ub2c8\ub2e4."));
        }
        User user = this.userService.updateUser(userId, updateInfo);
        if (user == null) {
            return ResponseEntity.status((int)404).body(BaseResponseBody.of(404, "\uc874\uc7ac\ud558\uc9c0 \uc54a\ub294 \uacc4\uc815\uc785\ub2c8\ub2e4."));
        }
        return ResponseEntity.ok(BaseResponseBody.of(200, "Success"));
    }

    @DeleteMapping(value={"/{userId}"})
    @ApiOperation(value="Delete user", notes="Delete the authenticated user and related data.")
    public ResponseEntity<? extends BaseResponseBody> deleteUser(@ApiIgnore Authentication authentication, @PathVariable(value="userId") String userId) {
        if (!this.isAuthenticatedUser(authentication, userId)) {
            return ResponseEntity.status((int)403).body(BaseResponseBody.of(403, "\uc811\uadfc \uad8c\ud55c\uc774 \uc5c6\uc2b5\ub2c8\ub2e4."));
        }
        this.userService.deleteUser(userId);
        return ResponseEntity.status((int)204).body(BaseResponseBody.of(204, "Success"));
    }

    private boolean isAuthenticatedUser(Authentication authentication, String userId) {
        if (authentication == null || authentication.getDetails() == null) {
            return false;
        }
        SsafyUserDetails userDetails = (SsafyUserDetails)authentication.getDetails();
        return userId.equals(userDetails.getUsername());
    }
}

