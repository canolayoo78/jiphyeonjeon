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
 *  org.springframework.security.crypto.password.PasswordEncoder
 *  org.springframework.web.bind.annotation.PostMapping
 *  org.springframework.web.bind.annotation.RequestBody
 *  org.springframework.web.bind.annotation.RequestMapping
 *  org.springframework.web.bind.annotation.RestController
 */
package com.ssafy.api.controller;

import com.ssafy.api.request.UserLoginPostReq;
import com.ssafy.api.response.UserLoginPostRes;
import com.ssafy.api.service.UserService;
import com.ssafy.common.model.response.BaseResponseBody;
import com.ssafy.common.util.JwtTokenUtil;
import com.ssafy.db.entity.User;
import io.swagger.annotations.Api;
import io.swagger.annotations.ApiOperation;
import io.swagger.annotations.ApiParam;
import io.swagger.annotations.ApiResponse;
import io.swagger.annotations.ApiResponses;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@Api(value="Auth API", tags={"Auth."})
@RestController
@RequestMapping(value={"/api/v1/auth"})
public class AuthController {
    @Autowired
    UserService userService;
    @Autowired
    PasswordEncoder passwordEncoder;

    @PostMapping(value={"/login"})
    @ApiOperation(value="Login", notes="Authenticate with user id and password, then issue a JWT token.")
    @ApiResponses(value={@ApiResponse(code=200, message="Success", response=UserLoginPostRes.class), @ApiResponse(code=401, message="Invalid password", response=BaseResponseBody.class), @ApiResponse(code=404, message="User not found", response=BaseResponseBody.class), @ApiResponse(code=500, message="Server error", response=BaseResponseBody.class)})
    public ResponseEntity<UserLoginPostRes> login(@RequestBody @ApiParam(value="Login request", required=true) UserLoginPostReq loginInfo) {
        String userId = loginInfo.getId();
        String password = loginInfo.getPassword();
        User user = this.userService.getUserByUserId(userId);
        if (user == null) {
            return ResponseEntity.status((int)404).body(UserLoginPostRes.of(404, "\uc874\uc7ac\ud558\uc9c0 \uc54a\ub294 \uacc4\uc815\uc785\ub2c8\ub2e4.", null));
        }
        if (this.passwordEncoder.matches((CharSequence)password, user.getPassword())) {
            return ResponseEntity.ok(UserLoginPostRes.of(200, "Success", JwtTokenUtil.getToken(userId)));
        }
        return ResponseEntity.status((int)401).body(UserLoginPostRes.of(401, "\uc798\ubabb\ub41c \ube44\ubc00\ubc88\ud638\uc785\ub2c8\ub2e4.", null));
    }
}

